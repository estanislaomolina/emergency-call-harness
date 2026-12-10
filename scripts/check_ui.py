"""Optional real-browser smoke check. Start the API/UI and install playwright first."""
import argparse
import json
import math
import re
import secrets
import struct
import tempfile
import urllib.request
import wave

from playwright.sync_api import expect, sync_playwright


def check_voice(browser, url):
    page = browser.new_page(permissions=["microphone"])
    page.add_init_script("""Object.defineProperty(window, 'speechSynthesis', {value:{
        getVoices: () => [{localService:true,lang:'es-AR'}],
        cancel: () => { window.canceled = (window.canceled || 0) + 1; },
        speak: (utterance) => { window.activeUtterance=utterance; utterance.onstart(); }
    }}); window.SpeechSynthesisUtterance = class { constructor(text){ this.text=text; } };""")
    page.goto(url)
    page.get_by_role("button", name="Simular una llamada", exact=True).click()
    page.get_by_role("button", name="Iniciar simulación").click()
    page.get_by_text("Micrófono", exact=True).click()
    player = page.frame_locator("iframe").first
    microphone = page.get_by_test_id("stAudioInput")
    expect(microphone.get_by_role("button", name="Record")).to_be_visible()
    player.get_by_role("button", name="Escuchar testigo").click()
    expect(player.get_by_text("Inicio de voz:", exact=False)).to_be_visible()
    player.get_by_role("button", name="Interrumpir y grabar").click()
    expect(microphone.get_by_role("button", name="Stop recording")).to_be_visible()
    status = player.get_by_text("Reproducción detenida · grabando")
    expect(status).to_be_visible()
    canceled = player.locator("body").evaluate(
        """(element) => {
            const frame = element.ownerDocument.defaultView;
            frame.activeUtterance.onstart();
            return frame.canceled;
        }""")
    assert canceled >= 2
    expect(status).to_be_visible()
    player.get_by_role("button", name="Escuchar testigo").click()
    expect(player.get_by_text("Detené la grabación antes de reproducir")).to_be_visible()
    page.close()


# Speech synthesis that keeps "speaking" until it is cancelled, so the witness is still talking
# when the fake microphone starts producing sound.
LONG_SPEECH = """Object.defineProperty(window, 'speechSynthesis', {value:{
    getVoices: () => [{localService:true, lang:'es-AR'}],
    speaking: false,
    cancel() { window.cancels = (window.cancels || 0) + 1; this.speaking = false; },
    speak(utterance) { this.speaking = true; window.spoken = (window.spoken || 0) + 1;
                       setTimeout(() => utterance.onstart && utterance.onstart(), 30); }
}}); window.SpeechSynthesisUtterance = class { constructor(text){ this.text = text; } };"""


def tone_file():
    """Two seconds of silence followed by one second of a loud 440 Hz tone, 16 kHz mono."""
    handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    rate = 16000
    frames = [0] * (2 * rate) + [int(20000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(rate)]
    with wave.open(handle.name, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(struct.pack(f"<{len(frames)}h", *frames))
    return handle.name


def check_voice_page(runner, channel, api_url):
    """Barge-in by voice: a sound on the microphone interrupts the witness without clicking."""
    workspace = secrets.token_urlsafe(32)
    request = urllib.request.Request(api_url + "/sessions", data=json.dumps({"scenario": "kiosco"}).encode(),
                                     headers={"X-Workspace": workspace, "Content-Type": "application/json"})
    sid = json.load(urllib.request.urlopen(request))["id"]
    browser = runner.chromium.launch(channel=channel, headless=True, args=[
        "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-audio-capture={tone_file()}", "--autoplay-policy=no-user-gesture-required"])
    page = browser.new_page(permissions=["microphone"])
    page.add_init_script(LONG_SPEECH)
    page.goto(f"{api_url}/voice#ws={workspace}&sid={sid}")
    page.get_by_role("textbox", name="Pregunta escrita").fill("¿Dónde ocurrió el incidente?")
    page.get_by_role("button", name="Enviar texto").click()
    expect(page.get_by_text("El choque ocurrió frente a Los Tilos 142.")).to_be_visible()
    expect(page.get_by_text("Turno confirmado")).to_be_visible()
    page.get_by_role("button", name="Activar micrófono").click()
    expect(page.get_by_text("(interrumpido)")).to_be_visible()
    assert page.evaluate("window.cancels") >= 1
    trace = json.load(urllib.request.urlopen(urllib.request.Request(
        f"{api_url}/sessions/{sid}", headers={"X-Workspace": workspace})))["trace"]
    for _ in range(50):
        if any(t["action"] == "voice_interrupted" for t in trace):
            break
        page.wait_for_timeout(100)
        trace = json.load(urllib.request.urlopen(urllib.request.Request(
            f"{api_url}/sessions/{sid}", headers={"X-Workspace": workspace})))["trace"]
    interrupted = [t["detail"] for t in trace if t["action"] == "voice_interrupted"]
    assert interrupted == ["generation=1 heard=0/1"], interrupted
    timings = {t["detail"].split()[-1]: t["elapsed_ms"] for t in trace if t["action"] == "voice_timing"}
    assert "request_to_first_sentence_ms" in timings and "request_to_first_audio_ms" in timings, timings
    browser.close()
    print("Interrupción por voz verificada:", timings)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8501")
    parser.add_argument("--channel", default="msedge")
    parser.add_argument("--voice", action="store_true", help="Prueba interrupción con STT habilitado.")
    parser.add_argument("--voice-page", metavar="API_URL",
                        help="Prueba la página de voz contra la API publicada, por ejemplo http://localhost:8000.")
    parser.add_argument("--skip-panel", action="store_true", help="Omite el recorrido del panel.")
    args = parser.parse_args()
    expect.set_options(timeout=45000)
    with sync_playwright() as runner:
        if args.voice_page:
            check_voice_page(runner, args.channel, args.voice_page.rstrip("/"))
        if args.skip_panel:
            return
        settings = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] if args.voice else []
        browser = runner.chromium.launch(channel=args.channel, headless=True, args=settings)
        page = browser.new_page()
        page.goto(args.url)
        expect(page.get_by_role("heading", name="Centro de operaciones")).to_be_visible()
        expect(page.get_by_text("Controles del harness", exact=True)).to_have_count(0)
        page.get_by_role("button", name="Cargar audio", exact=True).click()
        expect(page.get_by_text("Grabación de hasta dos minutos", exact=True)).to_be_visible()
        page.get_by_role("button", name="Inicio", exact=True).click()
        page.get_by_role("button", name="Simular una llamada", exact=True).click()
        expect(page.get_by_role("heading", name="Nueva simulación")).to_be_visible()
        expect(page.get_by_text("Dos ubicaciones en una llamada", exact=False)).to_be_visible()
        page.get_by_text("Configuración avanzada", exact=True).click()
        expect(page.get_by_text("Controles del harness", exact=True)).to_be_visible()
        expect(page.get_by_role("combobox", name="Proveedor")).to_be_visible()
        page.get_by_role("button", name="Iniciar simulación").click()
        page.get_by_role("button", name="Usar pregunta sugerida").click()
        question = page.get_by_role("textbox", name="Preguntale al testigo")
        expect(question).to_have_value(re.compile(r"Dónde ocurrió", re.IGNORECASE))
        expect(page.get_by_text("Ubicación del incidente · Pendiente", exact=True)).to_be_visible()
        question.fill("¿Dónde ocurrió el incidente?")
        page.get_by_role("button", name="Preguntar", exact=True).click()
        expect(page.get_by_text("Ubicación del incidente · frente a Los Tilos 142")).to_be_visible()
        page.get_by_role("button", name="Pedir ayuda al copiloto").click()
        expect(page.get_by_role("link", name="Ver la sugerencia en Tu próxima pregunta")).to_be_visible()
        page.get_by_text("Guía y reconexión", exact=True).click()
        page.get_by_role("button", name="Simular corte y reconexión").click()
        expect(page.get_by_text("volvió a comunicarse", exact=False)).to_be_visible()
        expect(page.get_by_text("reconnect", exact=False).first).to_be_visible()
        page.get_by_role("button", name="Ir a Despacho", exact=True).click()
        expect(page.get_by_role("button", name="Proponer asignación")).to_be_disabled()
        page.get_by_role("button", name="Confirmar esta dirección").click()
        expect(page.get_by_text("Dirección confirmada para el despacho.")).to_be_visible()
        page.get_by_role("button", name="Proponer asignación").click()
        page.get_by_role("button", name="Aprobar asignación").click()
        expect(page.get_by_text("Asignada", exact=True)).to_be_visible()
        expect(page.get_by_text("Flota del ejercicio", exact=True)).to_be_visible()
        expect(page.get_by_text("Fuera de servicio", exact=True)).to_be_visible()
        page.get_by_role("button", name="Incidentes", exact=True).click()
        expect(page.get_by_text("Acceso a mi registro", exact=True)).to_be_visible()
        expect(page.get_by_text("Carta guardada", exact=True)).to_be_visible()
        page.get_by_role("button", name="Laboratorio", exact=True).click()
        page.get_by_role("button", name="Reproducir escenario").click()
        expect(page.get_by_text("Inyección de fallos", exact=True)).to_be_visible()
        page.get_by_role("button", name="Cómo usar", exact=True).click()
        expect(page.get_by_role("heading", name="Cómo usar Emergency Call Harness")).to_be_visible()
        expect(page.get_by_role("heading", name="12. Reproducí y evaluá un escenario")).to_be_visible()
        expect(page.get_by_role("heading", name="Demo paso a paso")).to_be_visible()
        expect(page.locator(".st-key-usage_guide img")).to_have_count(12)
        assert not page.locator('[data-testid="stException"]').count()
        if args.voice:
            check_voice(browser, args.url)
        browser.close()
    print("Recorrido de navegador completado.")


if __name__ == "__main__":
    main()
