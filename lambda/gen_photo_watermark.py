"""
WARNING: If you modify this file or lambda/assets/ --> regenerate and commit lambda_watermark.zip
"""

import io
import math
import os
import urllib.parse
import boto3
from PIL import Image, ImageDraw, ImageFont
import json
from datetime import datetime, timezone

# Initialize AWS S3 client outside the handler for reuse across warm invocations
s3_client = boto3.client("s3")
dynamodb = boto3.resource('dynamodb')

DEFAULT_FONT_FILE = "adlam-display-latin-400-normal.ttf"

# env vars defined in Terraform code (ref: lambda-watermark.tf)
TABLE_NAME = os.environ['DYNAMODB_TABLE']
DESTINATION_PREFIX = os.environ['DESTINATION_PREFIX'] # "watermarks/"

table = dynamodb.Table(TABLE_NAME)

def _resolve_font_path() -> str:
    """
    Resolve the font path inside the Lambda package (lambda/assets/).
    """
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


def apply_diagonal_text_watermark(  image_bytes: bytes,
                                    watermark_text: str,
                                    font_path: str,
                                    angle_degrees: float = -30.0,
                                    opacity: int = 85,
                                    jpeg_quality: int = 85,
                                    ) -> bytes:
    """
    Add a repeated diagonal text watermark on image.
    The function returns a JPEG image as bytes.
    """

    # Open image from bytes
    with Image.open(io.BytesIO(image_bytes)) as img:
        # Convert image to RGBA for transparency support
        base_image = img.convert("RGBA")

    width, height = base_image.size

    # Create watermark overlay with the same size as the image
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    # Adapt font size depending on image width
    font_size = max(18, int(width * 0.03))

    font = ImageFont.truetype(font_path, font_size)

    # Calculate text size
    temp_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

    bbox = temp_draw.textbbox((0, 0), watermark_text, font=font)

    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]

    # Create one small rotated watermark image
    text_layer = Image.new("RGBA",
                            (text_width + 40, text_height + 40),
                            (0, 0, 0, 0))

    text_draw = ImageDraw.Draw(text_layer)

    text_draw.text((20, 20),
                    watermark_text,
                    font=font,
                    fill=(255, 255, 255, opacity),)

    # Rotate only the text, not the whole image
    rotated_text = text_layer.rotate(angle_degrees,
                                    expand=True,
                                    resample=Image.Resampling.BICUBIC,)

    rotated_width, rotated_height = rotated_text.size

    # Calculate spacing between watermarks
    step_x = max(rotated_width * 2, width // 3)
    step_y = max(rotated_height * 2, height // 3)

    # Draw multiple watermarks across the image
    for y in range(-rotated_height, height, step_y):
        for x in range(-rotated_width, width, step_x):
            overlay.alpha_composite(rotated_text,(x, y))

    # Merge watermark with original image
    result = Image.alpha_composite(base_image, overlay)

    # Convert RGBA to RGB because JPEG does not support transparency
    result = result.convert("RGB")

    # Export final JPEG image
    output = io.BytesIO()

    result.save(output,
                format="JPEG",
                quality=jpeg_quality,
                optimize=True,)

    return output.getvalue()


def lambda_handler(event, context):
    """
    Handle S3 ObjectCreated events via SNS on originals/ and write to watermarks/
    """
    
    watermark_text = os.environ["WATERMARK_TEXT"]
    font_path = _resolve_font_path()
    watermark_opacity = int(os.environ.get("WATERMARK_OPACITY", "60"))

    try:
        # 1. Extract S3 event payload from SNS message
        sns_record = event["Records"][0]["Sns"]
        s3_event = json.loads(sns_record["Message"])
        record = s3_event["Records"][0]

        bucket_name = record["s3"]["bucket"]["name"]

        # decode URL-encoded characters in the S3 object key (e.g., spaces as %20)
        raw_key = record["s3"]["object"]["key"]
        source_key = urllib.parse.unquote_plus(raw_key, encoding="utf-8")

        print(f"Processing image: {source_key} in bucket {bucket_name}")

        # 2. Prepare temporary paths
        file_name = os.path.basename(source_key)
        download_path = f"/tmp/{file_name}"
        upload_path = f"/tmp/watermark_{file_name}"

        # 3. Download original file from S3 to Lambda temp storage
        s3_client.download_file(bucket_name, source_key, download_path)

        # 4. Process image with watermark
        with open(download_path, "rb") as image_file:
            original_bytes = image_file.read()

        watermarked_bytes = apply_diagonal_text_watermark(
                                                    image_bytes=original_bytes,
                                                    watermark_text=watermark_text,
                                                    font_path=font_path,
                                                    angle_degrees=-30.0,
                                                    opacity=watermark_opacity)
        # save watermark temporarily
        with open(upload_path, "wb") as output_file:
            output_file.write(watermarked_bytes)

        # 5. Build destination key
        destination_key = f"{DESTINATION_PREFIX}{file_name}"

        # 6. Upload generated image to S3
        s3_client.upload_file(upload_path,
                              bucket_name,
                              destination_key,
                              ExtraArgs={"ContentType": "image/jpeg"} )

        print(f"Watermark successfully uploaded to: {destination_key}")

        # 7. Get generated file size in bytes
        file_size = os.path.getsize(upload_path)

        # 8. Write metadata to DynamoDB
        upload_timestamp = record.get("eventTime") or datetime.now(timezone.utc).isoformat()

        table.update_item(
            Key={"photo_id": file_name},
            UpdateExpression=("SET watermark_s3_key = :wm_key, " 
                                "original_filename = if_not_exists(original_filename, :fname), "
                                "upload_date = if_not_exists(upload_date, :udate)"),
            ExpressionAttributeValues={":wm_key": destination_key, 
                                       ":fname": file_name,
                                       ":udate" : upload_timestamp},
            )
        print(f"Metadata saved in DynamoDB for: {destination_key}")
        
        # 9. Clean up temporary files
        os.remove(download_path)
        os.remove(upload_path)

        return {
            "statusCode": 200,
            "body": f"Watermark created for {file_name}"
        }

    except Exception as e:
        print(f"Error processing watermark: {str(e)}")
        raise e
