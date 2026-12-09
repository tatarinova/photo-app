"""
WARNING: If you modify this file or lambda/assets/ --> regenerate and commit lambda_watermark.zip
"""

import io
import math
import os
import urllib.parse
import boto3
from PIL import Image, ImageDraw, ImageFont

# Initialize AWS S3 client outside the handler for reuse across warm invocations
s3_client = boto3.client("s3")

DEFAULT_FONT_FILE = "adlam-display-latin-400-normal.ttf"
DEFAULT_WATERMARK_TEXT = "example.com"
DEFAULT_DESTINATION_PREFIX = "watermarks/"


def _resolve_font_path() -> str:
    """Resolve the font path inside the Lambda package (lambda/assets/)."""
    font_filename = os.environ.get("WATERMARK_FONT_FILE", DEFAULT_FONT_FILE)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "assets", font_filename)


def _compute_diagonal_positions(
    img_width: int,
    img_height: int,
    text_width: int,
    text_height: int,
    target_count: int = 6,
) -> list[tuple[int, int]]:
    """
    Compute roughly 5-6 well-spaced positions across the image surface
    before diagonal rotation.
    """
    cols = 3
    rows = max(1, math.ceil(target_count / cols))

    step_x = img_width / cols
    step_y = img_height / rows

    positions: list[tuple[int, int]] = []
    for row in range(rows):
        for col in range(cols):
            if len(positions) >= target_count:
                break
            center_x = (col + 0.5) * step_x
            center_y = (row + 0.5) * step_y

            x = int(center_x - text_width / 2)
            y = int(center_y - text_height / 2)
            positions.append((x, y))

    return positions


def apply_diagonal_text_watermark(
    image_bytes: bytes,
    watermark_text: str,
    font_path: str,
    angle_degrees: float = -30.0,
    opacity: int = 85,
    jpeg_quality: int = 85,
) -> bytes:
    """
    Overlay a semi-transparent diagonal text watermark repeated 5-6 times
    across the image, returning JPEG bytes.
    """
    with Image.open(io.BytesIO(image_bytes)) as raw_img:
        base_rgba = raw_img.convert("RGBA")

    width, height = base_rgba.size

    # Scale font size proportionally to image width so it adapts to any resolution
    font_size = max(18, int(width * 0.032))
    font = ImageFont.truetype(font_path, font_size)

    # Measure text bounding box using a dummy draw context
    dummy_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bbox = dummy_draw.textbbox((0, 0), watermark_text, font=font)
    text_width = max(1, bbox[2] - bbox[0])
    text_height = max(1, bbox[3] - bbox[1])

    # Create a padded canvas before rotation so rotated edges are not clipped
    diagonal_span = int(math.hypot(width, height)) + max(text_width, text_height) * 2
    pattern_layer = Image.new("RGBA", (diagonal_span, diagonal_span), (0, 0, 0, 0))
    draw = ImageDraw.Draw(pattern_layer)

    # Offset to center the image area inside the larger rotation canvas
    offset_x = (diagonal_span - width) // 2
    offset_y = (diagonal_span - height) // 2

    positions = _compute_diagonal_positions(
        img_width=width,
        img_height=height,
        text_width=text_width,
        text_height=text_height,
        target_count=6,
    )

    # Semi-transparent white fill (adjust RGB if you prefer dark text on light photos)
    fill_color = (255, 255, 255, max(0, min(255, opacity)))

    for x, y in positions:
        draw.text(
            (offset_x + x - bbox[0], offset_y + y - bbox[1]),
            watermark_text,
            font=font,
            fill=fill_color,
        )

    # Rotate the text grid diagonally and crop back to original dimensions
    rotated_layer = pattern_layer.rotate(
        angle_degrees,
        expand=False,
        resample=Image.Resampling.BICUBIC,
    )

    crop_left = (diagonal_span - width) // 2
    crop_top = (diagonal_span - height) // 2
    overlay = rotated_layer.crop((crop_left, crop_top, crop_left + width, crop_top + height))

    # Composite watermark layer over base image and flatten to RGB for JPEG export
    watermarked_rgb = Image.alpha_composite(base_rgba, overlay).convert("RGB")

    output_buffer = io.BytesIO()
    watermarked_rgb.save(
        output_buffer,
        format="JPEG",
        quality=jpeg_quality,
        optimize=True,
    )
    output_buffer.seek(0)
    return output_buffer.getvalue()


def lambda_handler(event, context):
    """Handle S3 ObjectCreated events on originals/ and write to watermarks/."""
    dest_prefix = os.environ.get("DESTINATION_PREFIX", DEFAULT_DESTINATION_PREFIX).strip("/")
    watermark_text = os.environ.get("WATERMARK_TEXT", DEFAULT_WATERMARK_TEXT)
    font_path = _resolve_font_path()

    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        # Guard against unexpected prefixes or folder placeholder objects
        if not key.startswith("originals/") or key.endswith("/"):
            continue

        filename = key.rsplit("/", 1)[-1]
        if not filename:
            continue

        response = s3_client.get_object(Bucket=bucket, Key=key)
        original_bytes = response["Body"].read()

        watermarked_bytes = apply_diagonal_text_watermark(
            image_bytes=original_bytes,
            watermark_text=watermark_text,
            font_path=font_path,
            angle_degrees=-30.0,
            opacity=85,
        )

        # Normalize output extension to .jpg since output is encoded as JPEG
        base_name, _ = os.path.splitext(filename)
        dest_key = f"{dest_prefix}/{base_name}.jpg"

        s3_client.put_object(
            Bucket=bucket,
            Key=dest_key,
            Body=watermarked_bytes,
            ContentType="image/jpeg",
        )

    return {"statusCode": 200, "body": "Watermark processing completed"}