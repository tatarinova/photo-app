# 1. IAM role for the lambda
resource "aws_iam_role" "lambda_keywords_role" {
  name = "${local.resource_name}-lambda-keywords-role"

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
resource "aws_iam_policy" "lambda_keywords_policy" {
  name        = "${local.resource_name}-lambda-keywords-policy"
  description = "Permissions to read thumbnails from S3, update DynamoDB, and invoke Bedrock"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # Read thumbnails from S3 miniatures/ 
        Effect = "Allow"
        Action = [
          "s3:GetObject"
        ]
        Resource = "${data.terraform_remote_state.stateful.outputs.bucket_arn}/miniatures/*"
      },
      {
        # Update AI metadata fields on existing photo items in DynamoDB
        Effect = "Allow"
        Action = [
          "dynamodb:UpdateItem",
          "dynamodb:GetItem"
        ]
        Resource = data.terraform_remote_state.stateful.outputs.dynamodb_photo_metadata_arn
      },
      {
        # Invoke foundation model on Amazon Bedrock
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel"
        ]
        Resource = "*"
      },
      {
        # Allow CloudWatch Logs
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:*:*:*"
      }
    ]
  })
}

# Attach policy to Lambda role
resource "aws_iam_role_policy_attachment" "lambda_keywords_policy_attach" {
  role       = aws_iam_role.lambda_keywords_role.name
  policy_arn = aws_iam_policy.lambda_keywords_policy.arn
}

# 3. AWS Lambda function
resource "aws_lambda_function" "keywords_generator" {
  function_name = "${local.resource_name}-keywords-generator"
  role          = aws_iam_role.lambda_keywords_role.arn

  filename         = "../../../lambda/lambda_keywords.zip"
  source_code_hash = filebase64sha256("../../../lambda/lambda_keywords.zip")

  handler = "gen_photo_keywords.lambda_handler"
  runtime = "python3.12"

  memory_size = 512
  timeout     = 30

  environment {
    variables = {
      DYNAMODB_TABLE = data.terraform_remote_state.stateful.outputs.dynamodb_photo_metadata_name
      AI_MODEL_ID    = var.ai_model_id
      AI_LANGUAGE    = var.ai_language
      MAX_KEYWORDS   = tostring(var.max_keywords)
      AI_CONTEXT     = var.ai_context
    }
  }

  tags = local.common_tags
}

# 4. Allow S3 to invoke keywords Lambda
resource "aws_lambda_permission" "allow_bucket_keywords" {
  statement_id  = "AllowExecutionFromS3BucketKeywords"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.keywords_generator.arn
  principal     = "s3.amazonaws.com"
  source_arn    = data.terraform_remote_state.stateful.outputs.bucket_arn
}

