from fastapi import FastAPI, File, UploadFile, HTTPException, Depends, status
from app.s3 import upload_file_to_s3, generate_presigned_url, delete_file_from_s3
import socket
from app.dynamodb import (  save_photo_metadata,
                            get_photo_metadata,
                            list_all_photos_metadata,
                            delete_photo_metadata,
                            )
from app.config import ADMIN_USERNAME, ADMIN_PASSWORD
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import secrets
import os

app = FastAPI(root_path="/api")

security = HTTPBasic()

@app.get("/")
def root():
    return {"message": "Photo Gallery API"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/server")
def server():
    return {"hostname": socket.gethostname()}



def verify_admin(credentials: HTTPBasicCredentials = Depends(security)):
    """
    Verify admin username and password
    """

    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credentials required",
            headers={"WWW-Authenticate": "Basic"},
        )
    is_user_correct = secrets.compare_digest(credentials.username, ADMIN_USERNAME)
    is_pass_correct = secrets.compare_digest(credentials.password, ADMIN_PASSWORD)
    
    if not (is_user_correct and is_pass_correct):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access denied: Incorrect administrator credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username

# 1. UPLOAD PHOTO  (protected by password)
@app.post("/photos", dependencies=[Depends(verify_admin)])
async def upload_photo(file: UploadFile = File(...)):
    filename = os.path.basename(file.filename or "")
    if not filename:
        raise HTTPException(status_code=400, detail="Invalid filename")

    photo_id = filename
    s3_key = f"originals/{photo_id}"
    
    # save binary file to S3 (Lambdas will process and write metadata to DynamoDB)
    upload_file_to_s3(file.file, s3_key, file.content_type)

    return {
        "photo_id": photo_id,
        "filename": filename,
        "message": "uploaded successfully"
    }


# 2. LIST PHOTOS (public access)
# (DynamoDB advantage: fast retrieval + presigned URLs)
@app.get("/photos")
def list_photos():
    # read from DynamoDB instead of listing S3 (much faster)
    items = list_all_photos_metadata()
    photos = []

    for item in items:
        thumb_key = item.get("thumbnail_s3_key")
        orig_key = item.get("original_s3_key")
        wmark_key = item.get("watermark_s3_key")

        if not thumb_key and not orig_key and not wmark_key:
            continue

        thumb_url = generate_presigned_url(thumb_key) if thumb_key else None
        orig_url = generate_presigned_url(orig_key) if orig_key else None
        wmark_url = generate_presigned_url(wmark_key) if wmark_key else None

        source_filename = (
            item.get("original_filename")
            or (os.path.basename(orig_key) if orig_key else None)
            or (os.path.basename(wmark_key) if wmark_key else None)
            or (os.path.basename(thumb_key) if thumb_key else item["photo_id"])
        )


        photos.append({
            "photo_id": item["photo_id"],
            "filename": source_filename,
            "upload_date": item.get("upload_date"),
            "thumbnail_url": thumb_url,
            "original_url": orig_url,
            "watermark_url": wmark_url,
            "ai_description": item.get("ai_description"),
            "ai_keywords": item.get("ai_keywords", []),
            "ai_model_id": item.get("ai_model_id"),
        })

    return {"photos": photos}


# 3. DELETE PHOTO (password protected)
@app.delete("/photos/{photo_id}", dependencies=[Depends(verify_admin)])
def delete_photo(photo_id: str):
    clean_id = os.path.basename(photo_id)
    # step 1: retrieve metadata to get the original_key, thumbnail_key and watermark_key
    item = get_photo_metadata(clean_id) 
    if not item:
        raise HTTPException(status_code=404, detail="Photo not found")

    original_key = item.get("original_s3_key")
    thumbnail_key = item.get("thumbnail_s3_key")
    watermark_key = item.get("watermark_s3_key")

    # step 2: Delete binary files from each folder of S3 (original/, miniatures/, watermarks/)
    for key in (original_key, thumbnail_key, watermark_key):
        if key:
            delete_file_from_s3(key)

    # step 3: delete entry from DynamoDB
    delete_photo_metadata(clean_id)

    return {"photo_id": clean_id, "message": "deleted successfully"}