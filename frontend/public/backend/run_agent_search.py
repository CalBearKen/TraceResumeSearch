import os
import asyncio
import sys
from pathlib import Path

# In container, python packages and trace-engine-core are already in python path
sys.path.insert(0, "/app/trace-engine-core")
sys.path.insert(0, "/app/backend")

# Set TRACE_INDEX_DIR to container path
os.environ["TRACE_INDEX_DIR"] = "/app/trace_idx"

from agent import run_resume_search_agent

async def main():
    # User query from request 8 was searching "Berkeley"
    query1 = "Berkeley"
    print(f"=== Running Agent Search for: {query1} ===")
    async for chunk in run_resume_search_agent(query1):
        print(chunk)
        
    print("\n" + "="*50 + "\n")
    
    # Complex query from request 3
    query2 = """( ("Senior Software Engineer" OR "Backend Engineer" OR "Platform Engineer") AND (Java OR Kotlin) AND ("Spring Boot" OR microservices) AND (AWS OR Kubernetes OR Docker) AND ("distributed systems" OR scalability OR "high availability") ) NOT ( recruiter OR "project manager" OR "business analyst" OR intern )"""
    print(f"=== Running Agent Search for Complex Query: {query2} ===")
    async for chunk in run_resume_search_agent(query2):
        print(chunk)

if __name__ == "__main__":
    asyncio.run(main())
