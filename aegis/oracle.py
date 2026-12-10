"""Independent explicit observation contracts. No inferred intent."""
VERSION = "visible-text-exact/1"

def visible_text(nodes, package, expected):
    if not isinstance(expected, str) or not expected.strip() or len(expected)>256:
        raise ValueError("Expected text must contain 1–256 characters")
    target = [n for n in nodes if n.get("package")==package]
    if not target:
        return {"oracle":VERSION,"outcome":"inconclusive","expected":expected,
                "reason":"Target hierarchy not observable"}
    matches = [n.get("resource-id","") for n in target if n.get("text")==expected]
    return {"oracle":VERSION,"outcome":"pass" if matches else "fail",
            "expected":expected,"matching_resources":matches,
            "reason":"Exact text in target hierarchy" if matches else "Exact text absent from captured target hierarchy"}
