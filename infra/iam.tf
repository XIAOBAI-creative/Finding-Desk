resource "aws_iam_role" "lambda" {
  for_each = local.functions
  name     = "${local.prefix}-${each.key}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole"
    }]
  })
}
module "policies" {
  source     = "./modules/policies"
  bucket_arn = aws_s3_bucket.reports.arn
  table_arn  = aws_dynamodb_table.records.arn
  topic_arn  = var.enable_notifications ? aws_sns_topic.alerts[0].arn : ""
  logs       = { for role, log in aws_cloudwatch_log_group.function : role => log.arn }
  api_arn    = aws_apigatewayv2_api.desk.execution_arn
  # Construct from the reviewed sandbox ID to avoid a function -> role -> function cycle.
  import_arn = "arn:aws:lambda:${var.region}:${var.account_id}:function:${local.prefix}-import"
  routes     = local.routes
}
resource "aws_iam_role_policy" "lambda" {
  for_each = local.functions
  name     = "${local.prefix}-${each.key}-access"
  role     = aws_iam_role.lambda[each.key].id
  policy   = module.policies.policies[each.key]
}
