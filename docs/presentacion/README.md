# Kit de presentación

| Pieza | Archivo |
|---|---|
| **Deck (6 slides, 16:9)** | [`Mandale-deck.pdf`](Mandale-deck.pdf) |
| Fuente editable | [`deck.html`](deck.html) |
| Guion y preguntas del jurado | [`GUION-DECK.md`](GUION-DECK.md) |
| **QR a la demo** | [`qr-demo.png`](qr-demo.png) |
| **Video de respaldo (38 s, sin voz, con subtítulos)** | [`demo-respaldo.mp4`](demo-respaldo.mp4) |
| Slides sueltos | [`slides/`](slides/) |
| Capturas usadas en el deck | `live-*.png` |

- URL: **https://mandale.trebollabs.com** · acceso en un toque (“Entrar a la demo”).
- El video es un respaldo mudo: sirve si falla la red o el proyector; el guion va en `GUION-DECK.md`.
- Todo es una demo con datos simulados; la referencia bancaria (21 USD / 2–3 días) es del prototipo, no una tarifa.

## Regenerar

```bash
# QR
python3 -m venv .venv && .venv/bin/pip install 'qrcode[pil]'
.venv/bin/python - <<'PY'
import qrcode
q=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H,box_size=14,border=2)
q.add_data("https://mandale.trebollabs.com"); q.make(fit=True)
q.make_image(fill_color="#14120E",back_color="#F7F3EC").convert("RGB").resize((1024,1024)).save("qr-demo.png")
PY

# PDF + slides (requiere Playwright/Chromium)
python3 -m http.server 8098 &
node render_deck.cjs
```

El deck usa Fraunces de `frontend/public/fuentes/` y las capturas de `docs/diseno/evidencia/`.
