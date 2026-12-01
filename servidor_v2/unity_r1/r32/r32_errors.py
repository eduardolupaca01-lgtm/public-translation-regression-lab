"""Only bounded, fixed diagnostic codes may leave the R32 worker.
Never include paths, model data, game text or exception contents."""
CODES=["UNITY_R32_MODEL_EXTRACT","UNITY_R32_MODEL_PACKAGE_PIN","UNITY_R32_MODEL_PLAN_PIN","UNITY_R32_MODEL_FILE_PIN","UNITY_R32_MODEL_CLIENT","UNITY_R32_BASELINE_INFERENCE","UNITY_R32_CONTEXT_INFERENCE","UNITY_R32_BASELINE_NEURAL_OUTPUT","UNITY_R32_CONTEXT_NEURAL_OUTPUT","UNITY_R32_PARSER_PREPARE","UNITY_R32_PARSER_TIMEOUT","UNITY_R32_PARSER_EXIT","UNITY_R32_PREPUBLISH_DRIFT","UNITY_R32_JOURNAL","UNITY_R32_TRANSITION","UNITY_R32_OPERATION_HELD"]
KNOWN=frozenset(CODES)
def code(error):
    value=str(error)
    return value if value in KNOWN else "UNITY_R32_OPERATION_HELD"
def parser_code(text):
    # Only the explicitly emitted fixed parser marker may cross the boundary.
    for line in text.splitlines():
        if line.strip()=="UNITY_R32_PARSER_PREPARE":
            return "UNITY_R32_PARSER_PREPARE"
    return "UNITY_R32_PARSER_EXIT"
