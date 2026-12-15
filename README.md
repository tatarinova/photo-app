# Photo Gallery on AWS

A personal project to learn AWS and Terraform by building a photo gallery from scratch. 

## Overview 

Photo Gallery is a portfolio project that hosts a small website with photos on AWS.

The goal of this project is to:
- learn AWS services and Terraform
- practice Infrastructure as Code (IaC)
- build something that can also be shown as a professional portfolio project


The domain is registered on Namecheap.

The project is deployed on demand for demonstrations only. 
The infrastructure and the website are created with `terraform apply`, 
then removed with `terraform destroy` to avoid keeping AWS resources running permanently.

This project is still evolving, but the base architecture is already in place and functional.

## What it does

- Displays photos in a web gallery
- Exposes a Python backend API with **FastAPI**
- Stores uploaded photos in **Amazon S3**
- Automatically generates thumbnails with an **AWS Lambda** function
- Automatically generates watermarked images with an **AWS Lambda** function
- Automatically generates an AI image description and keywords with an **AWS Lambda** function using **Amazon Bedrock**
- Stores generated images in dedicated S3 folders (miniatures/ and watermarks/)
- Stores photo metadata in **Amazon DynamoDB**
- Runs the application in Docker containers on **EC2** instances
- Uses an **Auto Scaling Group** (ASG) with a minimum of 2 and a maximum of 4 EC2 instances
- Uses an **Application Load Balancer** (ALB) in front of the EC2 instances
- Deploys application changes automatically with **GitHub Actions**
- Pushes new container images to **Amazon ECR**
- Uses **IAM** roles, policies, and instance profiles with restricted permissions

## How it works

1. A new photo is uploaded to the S3 bucket (`originals/` folder).
2. The upload triggers an Amazon SNS notification.
3. SNS invokes the image processing Lambda functions.
3. One Lambda function generates a thumbnail.
4. The thumbnail is stored in the same bucket (`miniatures/` folder).
5. The Lambda function also writes photo metadata into DynamoDB.
6. Another Lambda function adds a diagonal watermark to the original image and stores it in the watermarks/ folder.
7. The thumbnail creation triggers a S3 notification.
8. A 3rd Lambda function sends the thumbnail to an AI model hosted on Amazon Bedrock.
9. The AI model generates a short image description and a list of keywords in the configured language.
10. The Lambda function updates the existing DynamoDB record with the AI-generated description, keywords, language, and Bedrock model ID.
11. The frontend displays the gallery through the backend API.

Photos can be added in two ways:
- directly from the AWS S3 console
- through the Swagger API interface, protected by password authentication

## AWS & tools used

- **AWS**: EC2, Auto Scaling Group, ALB, S3, DynamoDB, Lambda, SNS, Bedrock, ECR, IAM
- **Infrastructure as Code**: Terraform
- **Containers**: Docker, Docker Compose
- **CI/CD**: GitHub Actions
- **App code**: Python, FastAPI, HTML/CSS/JavaScript

## Infrastructure layout

The infrastructure is managed with Terraform and split into two parts:

- `stateful/` for permanent resources  
  - S3 buckets
  - DynamoDB
  - ECR

- `stateless/` for ephemeral resources  
  - ALB
  - Auto Scaling Group
  - EC2
  - Lambda
  - SNS
  - IAM
  - networking resources

The project also uses a separate S3 config bucket to store:
- `docker-compose.yml`
- `.env`

This makes it possible to update app configuration without recreating EC2 instances.

## Project structure

```text
├── .github/workflows/
├── backend/          # FastAPI app
├── frontend/         # Web UI
├── lambda/           # AWS Lambda functions
└── terraform/aws/
    ├── stateful/     # S3 buckets, DynamoDB, ECR
    └── stateless/    # ALB, ASG, EC2, Lambda, IAM, network, etc. 
```

## Next steps 

1. Improve the frontend (add "Upload" button, etc)

2. Display the AI-generated description and keywords in the frontend.

3. Add filtering and search based on AI-generated keywords.

4. Support multiple AI models and compare the generated results.