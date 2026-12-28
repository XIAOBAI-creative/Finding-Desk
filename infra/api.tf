resource "aws_apigatewayv2_api" "desk" {
  name          = "${local.prefix}-http"
  protocol_type = "HTTP"
}
resource "aws_apigatewayv2_integration" "api" {
  api_id                 = aws_apigatewayv2_api.desk.id
  integration_type       = "AWS_PROXY"
  integration_method     = "POST"
  integration_uri        = aws_lambda_function.desk["api"].invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 11000
}
resource "aws_apigatewayv2_route" "routes" {
  for_each           = local.routes
  api_id             = aws_apigatewayv2_api.desk.id
  route_key          = each.value
  authorization_type = "AWS_IAM"
  target             = "integrations/${aws_apigatewayv2_integration.api.id}"
}
resource "aws_apigatewayv2_stage" "dev" {
  api_id      = aws_apigatewayv2_api.desk.id
  name        = "dev"
  auto_deploy = true
  default_route_settings {
    throttling_rate_limit  = 3
    throttling_burst_limit = 6
  }
}
resource "aws_lambda_permission" "gateway" {
  for_each       = local.routes
  statement_id   = "SignedGateway-${each.key}"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.desk["api"].function_name
  principal      = "apigateway.amazonaws.com"
  source_arn     = module.policies.route_arns[each.key]
  source_account = var.account_id
}
