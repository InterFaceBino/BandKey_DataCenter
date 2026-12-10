"""Document query parameters enforced by the signature middleware."""

SIGNATURE_PARAMETERS = (
    ("nonce", "请求随机串，必须非空。"),
    ("token", "参与应用验签的公共参数，必须非空。私有接口另需 Authorization 会话令牌。"),
    ("app_id", "客户端应用标识。服务端配置应用标识时必填，且必须匹配。"),
    ("platform", "客户端平台，取值为 ios 或 android。传入时参与应用验签，旧客户端可省略。"),
    ("sign", "应用签名。按验签协议排序并拼接参数与应用密钥后计算 MD5 十六进制摘要。"),
)


def describe_signature_parameters(schema):
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            if path == "/api/bandkey/subscriptions/apple/notifications" and method == "post":
                continue
            parameters = operation.setdefault("parameters", [])
            for parameter in parameters:
                if (
                    parameter["in"] == "header" and parameter["name"] == "authorization"
                    and path != "/api/bandkey/feedback"
                ):
                    parameter["required"] = True
            documented = {(parameter["in"], parameter["name"]) for parameter in parameters}
            legacy_lexicon = path in {"/api/bandkey/lexicon", "/api/bandkey/lexicon/base/content"} and method == "get"
            signature_parameters = list(SIGNATURE_PARAMETERS)
            if method in {"post", "put", "patch", "delete"} and "requestBody" in operation:
                signature_parameters.append(
                    ("body_sha256", "原始请求体的 SHA-256 小写十六进制摘要，参与应用验签。发送请求体时必填。")
                )
            for name, description in signature_parameters:
                if ("query", name) in documented:
                    continue
                required = (
                    name in {"nonce", "sign"}
                    or (name == "token" and not legacy_lexicon)
                    or (name == "body_sha256" and operation["requestBody"].get("required", False))
                )
                parameters.append({
                    "name": name,
                    "in": "query",
                    "description": description if not (name == "token" and legacy_lexicon)
                    else "参与应用验签的公共参数。兼容旧版 iOS，允许省略。",
                    "required": required and path != "/api/health",
                    "schema": {"type": "string", "enum": ["ios", "android"]}
                    if name == "platform" else {"type": "string"},
                })
    return schema
