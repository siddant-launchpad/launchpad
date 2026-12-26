# The two fixed repos and their rules. Service repos belong to Launchpad itself: never add them here.
# Sign-in: the provider uses your `gh` login, so no token is stored in this folder.
terraform {
  required_version = "~> 1.16"
  required_providers {
    github = {
      source  = "integrations/github"
      version = "6.13.0"
    }
  }
}

provider "github" {
  owner = "siddant-launchpad"
}

locals {
  repos = {
    launchpad = {
      description = "Internal developer platform: launch a secure, monitored service from one form"
      homepage    = "https://siddant-launchpad.github.io/launchpad/"
      topics      = ["argocd", "cosign", "devops", "fastapi", "gitops", "internal-developer-platform", "kubernetes", "kyverno", "platform-engineering", "react", "supply-chain-security"]
      actions     = true
    }
    launchpad-gitops = {
      description = "Everything Argo CD deploys for Launchpad"
      actions     = false # nothing runs here, so a stray workflow can't either
    }
  }
}

resource "github_repository" "this" {
  for_each     = local.repos
  name         = each.key
  description  = each.value.description
  homepage_url = try(each.value.homepage, null)
  topics       = try(each.value.topics, null)
  visibility   = "public" # public repos get free Actions minutes and rulesets

  has_issues             = true
  has_projects           = false
  has_wiki               = false
  delete_branch_on_merge = true

  archive_on_destroy = true
  lifecycle {
    prevent_destroy = true
  }
}

resource "github_repository_ruleset" "main" {
  for_each    = local.repos
  name        = "protect-main"
  repository  = github_repository.this[each.key].name
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  # Direct pushes stay allowed (one maintainer, and Launchpad commits to GitOps). History can't be rewritten.
  rules {
    deletion         = true
    non_fast_forward = true
  }
}

resource "github_actions_repository_permissions" "this" {
  for_each             = local.repos
  repository           = github_repository.this[each.key].name
  enabled              = each.value.actions
  allowed_actions      = each.value.actions ? "all" : null
  sha_pinning_required = each.value.actions ? true : null
}

# The public demo: .github/workflows/demo.yml builds and publishes it
resource "github_repository_pages" "demo" {
  repository = github_repository.this["launchpad"].name
  build_type = "workflow"
}
