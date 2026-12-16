'''
WARNING : if you modify this file --> regenerate and commit lambda_miniature.zip
'''

import os
import urllib.parse  ### encoding / decoding
import boto3
from PIL import Image
import json

# Initialize AWS clients globally
s3_client = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')

# env vars defined in Terraform code (ref: lambda-miniature.tf)
TABLE_NAME = os.environ['DYNAMODB_TABLE']
DESTINATION_PREFIX = os.environ['DESTINATION_PREFIX'] # "miniatures/"

table = dynamodb.Table(TABLE_NAME)

def lambda_handler(event: dict, context: object) -> dict:
    """
    Handle S3 ObjectCreated events via SNS on originals/ and write to miniatures/
    """
    try:
        # 1. Extract S3 event payload from SNS message
        sns_record = event["Records"][0]["Sns"]
        s3_event = json.loads(sns_record["Message"])
        record = s3_event["Records"][0]

        bucket_name = record['s3']['bucket']['name']
        
        # decode URL-encoded characters in the S3 object key (e.g., spaces as %20)
        raw_key = record['s3']['object']['key']
        source_key = urllib.parse.unquote_plus(raw_key, encoding='utf-8')
        
        print(f"Processing image: {source_key} in bucket {bucket_name}")

        # 2. Prepare temporary paths 
        file_name = os.path.basename(source_key)
        download_path = f"/tmp/{file_name}"
        upload_path = f"/tmp/thumb_{file_name}"

        # 3. Download original file from S3 to Lambda temp storage 
        s3_client.download_file(bucket_name, source_key, download_path)

        # 4. Process image with Pillow (Resize)
        with Image.open(download_path) as img:

            # keep original format (JPEG, PNG, etc)
            img_format = img.format if img.format else "JPEG"
            
            # resize proportionally (max 800x800 pixels)
            max_size = (800, 800)
            img.thumbnail(max_size)
            
            # save thumbnail
            img.save(upload_path, format=img_format, quality=85)

        # 5. Build destination key for the thumbnail (miniatures/mon_image.jpg)
        destination_key = f"{DESTINATION_PREFIX}{file_name}"

        # 6. Upload generated thumbnail to S3 
        s3_client.upload_file(upload_path, 
                              bucket_name, 
                              destination_key, 
                              ExtraArgs={"ContentType": "image/jpeg"} )
        
        print(f"Thumbnail successfully uploaded to: {destination_key}")

        # 7. Get file size of the thumbnail in bytes
        file_size = os.path.getsize(upload_path)

        # 8. Write metadata to DynamoDB
        table.update_item(
            Key={"photo_id": file_name},
            UpdateExpression=(
                "SET thumbnail_s3_key = :thumb, "
                "original_s3_key = if_not_exists(original_s3_key, :orig), "
                "original_filename = if_not_exists(original_filename, :fname), "
                "upload_date = if_not_exists(upload_date, :udate), "
                "content_type = if_not_exists(content_type, :contype)"
            ),
            ExpressionAttributeValues={
                ":thumb": destination_key,
                ":orig": source_key,
                ":fname": file_name,
                ":udate": record['eventTime'],
                ":contype": f"image/{img_format.lower()}"
            },
        )
        print(f"Metadata saved in DynamoDB for: {file_name}")

        # 9. Clean up temporary files
        os.remove(download_path)
        os.remove(upload_path)

        return {
            "statusCode": 200,
            "body": f"Thumbnail created and metadata saved for {file_name}"
        }

    except Exception as e:
        print(f"Error processing thumbnail: {str(e)}")
        raise e