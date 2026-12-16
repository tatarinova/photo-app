# 1. IAM role for the lambda 
resource "aws_iam_role" "lambda_watermark_role" {
  name = "${local.resource_name}-lambda-watermark-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })
}

# 2. IAM policy for the lambda
resource "aws_iam_policy" "lambda_watermark_policy" {
  name        = "${local.resource_name}-lambda-watermark-policy"
  description = "Permissions to read originals, write watermarked images, and log"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # Read originals and write watermarked images
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject"
        ]
        Resource = [
          "${data.terraform_remote_state.stateful.outputs.bucket_arn}/originals/*",
          "${data.terraform_remote_state.stateful.outputs.bucket_arn}/watermarks/*"
        ]
      },
      {
        # Allow CloudWatch Logs creation and event writing
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        # allow DynamoDB table updates
        Effect = "Allow"
        Action = [
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:GetItem"
        ]
        Resource = data.terraform_remote_state.stateful.outputs.dynamodb_photo_metadata_arn
      }
    ]
  })
}

# Attach policy to watermark Lambda role
resource "aws_iam_role_policy_attachment" "lambda_watermark_policy_attach" {
  role       = aws_iam_role.lambda_watermark_role.name
  policy_arn = aws_iam_policy.lambda_watermark_policy.arn
}

# 3. AWS Lambda function
resource "aws_lambda_function" "watermark_generator" {
  function_name = "${local.resource_name}-watermark-generator"
  role          = aws_iam_role.lambda_watermark_role.arn

  # ZIP containing gen_photo_watermark.py, assets/ and dependencies (Pillow)
  filename         = "../../../lambda/lambda_watermark.zip"
  source_code_hash = filebase64sha256("../../../lambda/lambda_watermark.zip")

  handler = "gen_photo_watermark.lambda_handler"
  runtime = "python3.9"

  # Increase RAM and timeout for image processing (default : 128, 3 sec)
  memory_size = 1024
  timeout     = 15

  # Pass non-committed domain_name from terraform.tfvars via environment variables
  environment {
    variables = {
      WATERMARK_TEXT     = var.domain_name
      DESTINATION_PREFIX = "watermarks/"
      WATERMARK_OPACITY  = "60"
      DYNAMODB_TABLE = data.terraform_remote_state.stateful.outputs.dynamodb_photo_metadata_name
    }
  }
}

# 4. Allow SNS to invoke watermark Lambda
resource "aws_lambda_permission" "allow_sns_watermark" {
  statement_id  = "AllowExecutionFromSNSWatermark"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.watermark_generator.arn
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.photo_uploaded.arn
}

# 5. Subscribe watermark Lambda to photo upload SNS topic
resource "aws_sns_topic_subscription" "watermark_from_sns" {
  topic_arn = aws_sns_topic.photo_uploaded.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.watermark_generator.arn
  depends_on = [aws_lambda_permission.allow_sns_watermark]
}

