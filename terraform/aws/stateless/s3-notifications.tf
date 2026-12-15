resource "aws_sns_topic" "photo_uploaded" {
  name = "${local.resource_name}-photo-uploaded"
}

resource "aws_sns_topic_policy" "photo_uploaded_allow_s3" {
  arn = aws_sns_topic.photo_uploaded.arn

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowS3PublishPhotoEvents"
        Effect    = "Allow"
        Principal = { Service = "s3.amazonaws.com" }
        Action    = "sns:Publish"
        Resource  = aws_sns_topic.photo_uploaded.arn
        Condition = {
          ArnEquals = {
            "aws:SourceArn" = data.terraform_remote_state.stateful.outputs.bucket_arn
          }
        }
      }
    ]
  })
}

resource "aws_s3_bucket_notification" "bucket_notification" {
  bucket = data.terraform_remote_state.stateful.outputs.bucket_name

  topic {
    topic_arn     = aws_sns_topic.photo_uploaded.arn
    events        = ["s3:ObjectCreated:*"]
    filter_prefix = "originals/"
    filter_suffix = ".jpg"
  }

  lambda_function {
    lambda_function_arn = aws_lambda_function.keywords_generator.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "miniatures/"
    filter_suffix       = ".jpg"
  }

  depends_on = [aws_sns_topic_policy.photo_uploaded_allow_s3,
                aws_lambda_permission.allow_bucket_keywords]
}
