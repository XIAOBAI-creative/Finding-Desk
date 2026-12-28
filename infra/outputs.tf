output "api_url" {
  value = "${aws_apigatewayv2_api.desk.api_endpoint}/${aws_apigatewayv2_stage.dev.name}"
}
output "bucket" {
  value = aws_s3_bucket.reports.id
}
output "table" {
  value = aws_dynamodb_table.records.name
}
output "functions" {
  value = { for k, f in aws_lambda_function.desk : k => f.function_name }
}
# These two policy documents are for review and separate attachment by an administrator.
output "proxy_policy" {
  sensitive = true
  value     = module.policies.policies.proxy
}
output "maintenance_policy" {
  sensitive = true
  value     = module.policies.policies.maintenance
}
