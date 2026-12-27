# Launchpad on AWS: the public HTTPS addresses, and nothing else. It runs on Self-Heal's node, as it does on the laptop.
# Browser -> CloudFront (HTTPS) -> CloudFront's private way into the VPC -> port 80 of the node -> Traefik.
# No domain, no load balancer and no web port open to the internet. Create with `make cloud-up`, remove with `make cloud-down`.
terraform {
  required_version = ">= 1.15"
  required_providers {
    aws = { source = "hashicorp/aws", version = "6.75.0" }
  }
  # Self-Heal's state bucket. Its name contains the AWS account ID, so the Makefile passes it at init (public repo).
  backend "s3" {
    key          = "launchpad.tfstate"
    region       = "ap-south-1"
    use_lockfile = true
  }
}

provider "aws" {
  region = "ap-south-1"
  default_tags { tags = { Project = "launchpad" } }
}

# "No matching EC2 Instance"? Self-Heal's node isn't running: `make cloud-public` there comes first
data "aws_instance" "node" {
  filter {
    name   = "tag:Name"
    values = ["self-heal"]
  }
  filter {
    name   = "instance-state-name"
    values = ["running"]
  }
}

data "aws_subnet" "node" {
  id = data.aws_instance.node.subnet_id
}

resource "aws_cloudfront_vpc_origin" "node" {
  vpc_origin_endpoint_config {
    name                   = "launchpad"
    arn                    = data.aws_instance.node.arn
    http_port              = 80
    https_port             = 443
    origin_protocol_policy = "http-only" # this stretch is private, inside AWS
    origin_ssl_protocols {
      items    = ["TLSv1.2"]
      quantity = 1
    }
  }
}

# AWS makes this group together with the first VPC origin. Only our own CloudFront addresses are in it.
data "aws_security_group" "cloudfront" {
  name       = "CloudFront-VPCOrigins-Service-SG"
  vpc_id     = data.aws_subnet.node.vpc_id
  depends_on = [aws_cloudfront_vpc_origin.node]
}

resource "aws_vpc_security_group_ingress_rule" "web" {
  security_group_id            = one(data.aws_instance.node.vpc_security_group_ids)
  description                  = "Launchpad, from its CloudFront addresses only"
  referenced_security_group_id = data.aws_security_group.cloudfront.id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
}

data "aws_cloudfront_cache_policy" "none" {
  name = "Managed-CachingDisabled"
}

# Passes on everything, also the Host header: Traefik tells the two addresses apart by it
data "aws_cloudfront_origin_request_policy" "all" {
  name = "Managed-AllViewer"
}

# Two addresses, because the services run other people's code: on Launchpad's own address, a page of a service could use
# the visitor's Launchpad session.
resource "aws_cloudfront_distribution" "this" {
  for_each    = toset(["launchpad", "services"])
  enabled     = true
  comment     = "launchpad: ${each.key}"
  price_class = "PriceClass_200" # includes India

  origin {
    origin_id   = "node"
    domain_name = data.aws_instance.node.private_dns
    vpc_origin_config {
      vpc_origin_id = aws_cloudfront_vpc_origin.node.id
    }
  }

  default_cache_behavior {
    target_origin_id         = "node"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = data.aws_cloudfront_cache_policy.none.id
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all.id
  }

  restrictions {
    geo_restriction { restriction_type = "none" }
  }

  viewer_certificate { cloudfront_default_certificate = true }
}

output "hosts" {
  description = "The two addresses, read by infra/cloud-gitops.py"
  value       = { for name, d in aws_cloudfront_distribution.this : name => d.domain_name }
}
