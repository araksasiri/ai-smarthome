from io import BytesIO
import qrcode


def generate_box_qr_png(payload_url: str) -> bytes:
    """Generates a crisp QR code PNG for box sticker printing."""
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(payload_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1f5c3f", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
