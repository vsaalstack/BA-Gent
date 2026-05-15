"""Canonical pipeline step keys for UI timeline + LangGraph alignment."""

PIPELINE_STEPS: list[tuple[str, int]] = [
    ("uploading_files", 10),
    ("parsing_documents", 20),
    ("ocr_extraction", 30),
    ("embedding_generation", 40),
    ("requirement_classification", 50),
    ("similarity_search", 60),
    ("requirement_analysis", 70),
    ("feature_extraction", 80),
    ("admin_module_generation", 90),
    ("frontend_page_generation", 100),
    ("api_analysis", 110),
    ("risk_analysis", 120),
    ("milestone_generation", 130),
    ("clarification_generation", 140),
    ("sow_generation", 150),
    ("excel_generation", 160),
    ("validation", 170),
    ("export_generation", 180),
]
