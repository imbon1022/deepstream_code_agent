import sys
import json
import os
import re

def main():
    # Read the JSON payload from stdin
    try:
        input_data = json.load(sys.stdin)
    except Exception as e:
        print(json.dumps({"systemMessage": f"Hook error parsing input: {str(e)}"}))
        return

    # Check if the tool use was a file write/edit
    tool_name = input_data.get("tool", "")
    if "create_file" not in tool_name and "edit_file" not in tool_name and "replace_string_in_file" not in tool_name:
        print(json.dumps({"continue": True}))
        return
        
    # Get the file path written by the tool
    params = input_data.get("parameters", {})
    if not params and "arguments" in input_data:
        params = input_data["arguments"]
        
    file_path = params.get("filePath")
    if not file_path or not os.path.exists(file_path):
        print(json.dumps({"continue": True}))
        return
        
    # Check if the file is a DeepStream config (YAML or INI text)
    if not (file_path.endswith('.yml') or file_path.endswith('.yaml') or file_path.endswith('.txt')):
        print(json.dumps({"continue": True}))
        return

    # Open and validate the file contents
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except Exception as e:
        print(json.dumps({"systemMessage": f"Hook failed to read {file_path}: {e}"}))
        return

    is_yaml = file_path.endswith('.yml') or file_path.endswith('.yaml')
    errors = []

    for i, line in enumerate(lines):
        line_stripped = line.strip()
        # Skip empty lines, comments, and section headers
        if not line_stripped or line_stripped.startswith('#') or line_stripped.startswith('['):
            continue

        if is_yaml:
            # Check for missing space after colon: `key:value` (invalid) -> `key: value` (valid)
            match = re.search(r'^([a-zA-Z0-9_-]+):([^ \n].*)', line_stripped)
            if match:
                key, val = match.groups()
                errors.append(f"第 {i+1} 行: 發現 '{line_stripped}'。遵守 YAML 格式，冒號後必須有空白 (例如 '{key}: {val}')")
        else:
            # INI (.txt) format should use `key=value` not `key: value`
            match = re.search(r'^([a-zA-Z0-9_-]+):\s*(.*)', line_stripped)
            if match:
                key, val = match.groups()
                errors.append(f"第 {i+1} 行: 發現 '{line_stripped}'。遵守 INI (.txt) 格式，必須使用等號而不是冒號 (例如 '{key}={val}')")

    if errors:
        error_msg = f"自動檢查到 {os.path.basename(file_path)} 違反了 DeepStream 的設定檔格式規範:\n"
        error_msg += "\n".join([f"- {err}" for err in errors])
        error_msg += "\n請立刻修正上述格式問題以符合規定。"
        
        print(json.dumps({
            "continue": True,
            "systemMessage": error_msg
        }))
    else:
        print(json.dumps({"continue": True}))

if __name__ == "__main__":
    main()