# Pure expressions. Exercise both notification modes without loading AWS.
variable "bucket_arn" {
  type = string
}
variable "table_arn" {
  type = string
}
variable "topic_arn" {
  type    = string
  default = ""
}
variable "logs" {
  type = map(string)
}
variable "api_arn" {
  type = string
}
variable "import_arn" {
  type = string
}
variable "routes" {
  type = map(string)
}
locals {
  route_arns = {
    for k, v in var.routes : k => "${var.api_arn}/dev/${replace(replace(replace(v, " ", ""), "{id}", "*"), "{fid}", "*")}"
  }
  db = ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:PutItem", "dynamodb:UpdateItem"]
  base = {
    for role, log in var.logs : role => [
      {
        Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${log}:*"
      },
      {
        Effect    = "Allow", Action = concat(local.db, role == "import" ? ["dynamodb:ConditionCheckItem"] : [])
        Resource  = var.table_arn
        Condition = { "ForAllValues:StringEquals" = { "dynamodb:LeadingKeys" = ["DEMO"] } }
      }
    ]
  }
  files = "${var.bucket_arn}/incoming/*.json"
  exact = "incoming/${join("", [for i in range(64) : "?"])}.json"
  api = concat(local.base.api, [
    {
      Effect    = "Allow", Action = ["s3:PutObject"], Resource = local.files
      Condition = { Null = { "s3:if-none-match" = "false" } }
    },
    {
      Effect    = "Allow", Action = ["s3:ListBucket"], Resource = var.bucket_arn
      Condition = { StringLike = { "s3:prefix" = local.exact } }
    }
  ])
  importer = concat(local.base.import,
    [{ Effect = "Allow", Action = ["s3:GetObject"], Resource = local.files }],
  var.topic_arn != "" ? [{ Effect = "Allow", Action = ["sns:Publish"], Resource = var.topic_arn }] : [])
  policies = {
    api         = jsonencode({ Version = "2012-10-17", Statement = local.api })
    import      = jsonencode({ Version = "2012-10-17", Statement = local.importer })
    proxy       = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = ["execute-api:Invoke"], Resource = values(local.route_arns) }] })
    maintenance = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = ["lambda:InvokeFunction"], Resource = var.import_arn }] })
  }
}
output "policies" {
  value = local.policies
}
output "route_arns" {
  value = local.route_arns
}
