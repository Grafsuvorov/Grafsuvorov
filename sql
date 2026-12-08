def get_model_name(schema_name: str, table_name: str) -> str:
    table_name = table_name.replace('\\', '').replace('/', '').lower()
    return f"{schema_name}_s_{table_name}"
