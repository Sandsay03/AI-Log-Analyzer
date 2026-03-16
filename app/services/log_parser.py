import re
from datetime import datetime

# Log parser to extract structured data from log lines
def parse_log(log_line):

    pattern = r"(.*?) (INFO|ERROR|WARNING) (.*)"
    match = re.match(pattern, log_line)

    if match:
        return {
            "timestamp": datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S"),
            "log_level": match.group(2),
            "message": match.group(3)     
            }
    
    return None