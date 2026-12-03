"""Optional real-browser smoke check. Start the API/UI and install playwright first."""
import argparse

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8501")
    parser.add_argument("--channel", default="msedge")
    args = parser.parse_args()
    expect.set_options(timeout=45000)
    with sync_playwright() as runner:
        browser = runner.chromium.launch(channel=args.channel, headless=True)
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
        browser.close()
    print("Recorrido de navegador completado.")


if __name__ == "__main__":
    main()
