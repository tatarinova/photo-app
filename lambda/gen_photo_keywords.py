import json
import os
import urllib.parse
import boto3
import re

# 1. Initialize AWS clients and environment configuration outside the handler
s3_client = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
bedrock_runtime = boto3.client("bedrock-runtime")

DYNAMODB_TABLE = os.environ["DYNAMODB_TABLE"]
table = dynamodb.Table(DYNAMODB_TABLE)

AI_MODEL_ID = os.environ["AI_MODEL_ID"]
AI_LANGUAGE = os.environ["AI_LANGUAGE"]
MAX_KEYWORDS = int(os.environ["MAX_KEYWORDS"])
AI_CONTEXT = os.environ["AI_CONTEXT"]

def _build_prompt(language: str, max_keywords: int, context: str) -> str:
    """
    Build a prompt asking for a description and keywords as JSON.
    """
    return (
        f"You are an assistant for a {context} platform. "
        f"Analyze the provided thumbnail image and write a concise (about 10 words) description in {language}, "
        f"plus up to {max_keywords} relevant search keywords in {language}. "
        f'Respond ONLY with valid JSON matching this schema: '
        f'{{"description": "...", "keywords": ["...", "..."]}}.'
    )

def _image_format_from_content_type(content_type: str) -> str:
    """
    Map MIME content-type to Bedrock Converse image format string.
    """
    mapping = {
        "image/jpeg": "jpeg",
        "image/jpg": "jpeg",
        "image/png": "png",
    }
    return mapping.get((content_type or "").lower(), "jpeg")

def _parse_ai_json(raw_text: str) -> tuple[str, list[str]]:
    """
    Parse JSON response from the model, stripping optional markdown fences.
    """
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    """
    r"^```(?:json)?\\s*|\\s*```$"
    Exemple : 
        ```json
        {"description": "Sunset over mountains", "keywords": ["sunset", "mountains"]}
        ```
        replace ```json (or just ```) or space(s) or \n or \t in the beggining (^)
                OR
                ``` or space(s) or \n or \t in the end ($)
        
        ===> {"description": "Sunset over mountains", "keywords": ["sunset", "mountains"]}

    """

    data = json.loads(cleaned)
    description = str(data.get("description", "")).strip()
    raw_keywords = data.get("keywords", [])

    if not isinstance(raw_keywords, list):
        raw_keywords = []

    keywords = [str(kw).strip() for kw in raw_keywords if str(kw).strip()]
    return description, keywords

def _call_ai_assistant(image_bytes: bytes, content_type: str) -> tuple[str, list[str]]:
    """
    Call the multimodal AI model and return (description, keywords).
    """
    prompt = _build_prompt(AI_LANGUAGE, MAX_KEYWORDS, AI_CONTEXT)
    image_format = _image_format_from_content_type(content_type)

    response = bedrock_runtime.converse(
        modelId=AI_MODEL_ID,
        messages=[
            {
                "role": "user",
                "content": [
                    {"text": prompt},
                    {"image": {
                            "format": image_format,
                            "source": {"bytes": image_bytes} } },
                ],
            }
        ],
        inferenceConfig={"temperature": 0.2, "maxTokens": 1024},
    )

    content_blocks = response.get("output", {}).get("message", {}).get("content", [])
    text_parts = [block["text"] for block in content_blocks if "text" in block]
    full_text = "\n".join(text_parts)

    return _parse_ai_json(full_text)


def _update_dynamodb_metadata(photo_id: str, description: str, keywords: list[str]) -> None:
    """
    Update the existing photo item in DynamoDB with AI-generated fields.
    """
    table.update_item(
        Key={"photo_id": photo_id},
        UpdateExpression=(
            "SET ai_description = :desc, "
            "ai_keywords = :kw, "
            "ai_language = :lang, "
            "ai_model_id = :ai_model"
        ),
        ExpressionAttributeValues={
            ":desc": description,
            ":kw": keywords,
            ":lang": AI_LANGUAGE,
            ":ai_model": AI_MODEL_ID
        },
    )


def lambda_handler(event: dict, context: object) -> dict:
    """
    Handle direct S3 ObjectCreated events on miniatures/ and enrich DynamoDB.
    """
    try:
        for record in event.get("Records", []):
            bucket = record["s3"]["bucket"]["name"]
            raw_key = record["s3"]["object"]["key"]
            source_key = urllib.parse.unquote_plus(raw_key, encoding="utf-8")

            # Guard against other prefixes or folder objects
            if not source_key.startswith("miniatures/") or source_key.endswith("/"):
                continue

            file_name = os.path.basename(source_key)
            print(f"Processing image: {file_name} in bucket {bucket}/miniatures")

            response = s3_client.get_object(Bucket=bucket, Key=source_key)
            thumbnail_bytes = response["Body"].read()
            content_type = response.get("ContentType", "image/jpeg")

            description, keywords = _call_ai_assistant(thumbnail_bytes, content_type)
            _update_dynamodb_metadata(file_name, description, keywords)

            print(f"Successfully updated DynamoDB for {file_name}")

        return {"statusCode": 200, "body": "Keywords generation completed for {source_key}"}
    except Exception as exc:
        print(f"Error generating keywords: {exc}")
        raise