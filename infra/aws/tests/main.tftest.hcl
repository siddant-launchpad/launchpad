# Offline: AWS is mocked, so no account or credentials are needed and nothing is created.
mock_provider "aws" {
  mock_data "aws_instance" {
    defaults = {
      arn                    = "arn:aws:ec2:ap-south-1:123456789012:instance/i-0123456789abcdef0"
      private_dns            = "ip-10-20-1-5.ap-south-1.compute.internal"
      vpc_security_group_ids = ["sg-node"]
    }
  }
  mock_data "aws_security_group" {
    defaults = { id = "sg-cloudfront" }
  }
}

run "only_cloudfront_comes_in" {
  command = apply # mocked
  assert {
    condition = (aws_vpc_security_group_ingress_rule.web.referenced_security_group_id == "sg-cloudfront"
      && aws_vpc_security_group_ingress_rule.web.cidr_ipv4 == null
    && aws_vpc_security_group_ingress_rule.web.from_port == 80 && aws_vpc_security_group_ingress_rule.web.to_port == 80)
    error_message = "Only CloudFront may come in, and only to Traefik."
  }
  assert {
    condition     = alltrue([for d in aws_cloudfront_distribution.this : d.default_cache_behavior[0].viewer_protocol_policy == "redirect-to-https"])
    error_message = "Sign-in needs HTTPS."
  }
  assert {
    condition     = toset(keys(output.hosts)) == toset(["launchpad", "services"])
    error_message = "Services must not share Launchpad's address."
  }
}
