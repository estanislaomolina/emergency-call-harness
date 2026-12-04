"""Optional real-browser smoke check. Start the API/UI and install playwright first."""
import argparse

from playwright.sync_api import expect, sync_playwright


def check_voice(browser, url):
    page = browser.new_page(permissions=["microphone"])
    page.add_init_script("""Object.defineProperty(window, 'speechSynthesis', {value:{
        getVoices: () => [{localService:true,lang:'es-AR'}],
        cancel: () => { window.canceled = (window.canceled || 0) + 1; },
        speak: (utterance) => { window.activeUtterance=utterance; utterance.onstart(); }
    }}); window.SpeechSynthesisUtterance = class { constructor(text){ this.text=text; } };""")
    page.goto(url)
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8501")
    parser.add_argument("--channel", default="msedge")
    parser.add_argument("--voice", action="store_true", help="Prueba interrupción con STT habilitado.")
    args = parser.parse_args()
    expect.set_options(timeout=45000)
    with sync_playwright() as runner:
        settings = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] if args.voice else []
        browser = runner.chromium.launch(channel=args.channel, headless=True, args=settings)
        page = browser.new_page()
        page.goto(args.url)
        page.get_by_role("button", name="Iniciar simulación").click()
        page.get_by_role("textbox", name="Preguntale al testigo").fill("¿Dónde ocurrió el incidente?")
        page.get_by_role("button", name="Preguntar", exact=True).click()
        expect(page.get_by_text("Ubicación del incidente · frente a Los Tilos 142")).to_be_visible()
        page.get_by_text("Registro de incidentes", exact=True).click()
        expect(page.get_by_text("Carta guardada", exact=True)).to_be_visible()
        page.get_by_text("Laboratorio", exact=True).click()
        page.get_by_role("button", name="Reproducir escenario").click()
        expect(page.get_by_text("Inyección de fallos", exact=True)).to_be_visible()
        assert not page.locator('[data-testid="stException"]').count()
        if args.voice:
            check_voice(browser, args.url)
        browser.close()
    print("Recorrido de navegador completado.")


if __name__ == "__main__":
    main()
