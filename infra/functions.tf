resource "aws_sns_topic" "alerts" {
  count = var.enable_notifications ? 1 : 0
  name  = "${local.prefix}-alerts"
}
resource "aws_cloudwatch_log_group" "function" {
  for_each          = local.functions
  name              = "/aws/lambda/${local.prefix}-${each.key}"
  retention_in_days = 7
}
resource "aws_lambda_function" "desk" {
  for_each         = local.functions
  function_name    = "${local.prefix}-${each.key}"
  role             = aws_iam_role.lambda[each.key].arn
  runtime          = "python3.13"
  architectures    = ["x86_64"]
  memory_size      = 256
  timeout          = each.value
  filename         = "${path.module}/../dist/${each.key}.zip"
  source_code_hash = filebase64sha256("${path.module}/../dist/${each.key}.zip")
  handler          = "finding_desk.handlers.${each.key}_lambda.handler"
  environment {
    variables = {
      FD_BUCKET    = aws_s3_bucket.reports.id
      FD_TABLE     = aws_dynamodb_table.records.name
      FD_NOTIFY    = tostring(each.key == "import" && var.enable_notifications)
      FD_TOPIC_ARN = each.key == "import" && var.enable_notifications ? aws_sns_topic.alerts[0].arn : ""
    }
  }
  depends_on = [aws_cloudwatch_log_group.function, aws_iam_role_policy.lambda]
}
resource "aws_lambda_function_event_invoke_config" "importer" {
  function_name                = aws_lambda_function.desk["import"].function_name
  maximum_retry_attempts       = 2
  maximum_event_age_in_seconds = 3600
}
resource "aws_lambda_permission" "s3" {
  statement_id   = "OnlyProjectBucket"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.desk["import"].function_name
  principal      = "s3.amazonaws.com"
  source_arn     = aws_s3_bucket.reports.arn
  source_account = var.account_id
}
resource "aws_s3_bucket_notification" "reports" {
  bucket = aws_s3_bucket.reports.id
  lambda_function {
    lambda_function_arn = aws_lambda_function.desk["import"].arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "incoming/"
    filter_suffix       = ".json"
  }
  depends_on = [aws_lambda_permission.s3, aws_lambda_function_event_invoke_config.importer]
}
resource "aws_cloudwatch_metric_alarm" "import_errors" {
  alarm_name          = "${local.prefix}-import-errors"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.desk["import"].function_name }
  statistic           = "Sum"
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  period              = 300
  evaluation_periods  = 1
  treat_missing_data  = "notBreaching"
  alarm_description   = "Inspect importer logs, Throttles and Duration before replay."
}
