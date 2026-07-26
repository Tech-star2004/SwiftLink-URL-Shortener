import subprocess
import time
import requests
import sys
import os

def run_tests():
    # Enable testing mode flag for DB/env loaders
    os.environ["TESTING"] = "True"
    # Set environment variables for test DB
    os.environ["DATABASE_URL"] = "sqlite:///./test_url_shortener.db"
    # Set test base URL env var
    os.environ["BASE_URL"] = "https://test-tunnel.ngrok-free.app"
    
    # 1. Start FastAPI server in background on port 8089
    print("Starting FastAPI test server on port 8089...")
    log_file = open("server_test.log", "w")
    server_process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8089"],
        stdout=log_file,
        stderr=log_file
    )
    
    # Give the server a moment to spin up and check responsiveness
    print("Waiting for test server to become responsive...")
    server_ready = False
    for i in range(10):
        # Check if process terminated early
        ret_code = server_process.poll()
        if ret_code is not None:
            log_file.close()
            print(f"Error: Server process terminated early with exit code {ret_code}")
            if os.path.exists("server_test.log"):
                with open("server_test.log", "r") as f:
                    print("Server Logs:")
                    print(f.read())
            sys.exit(1)
            
        try:
            resp = requests.get("http://127.0.0.1:8089/", timeout=1.0)
            server_ready = True
            print(f"  Success: Server became responsive in {i+1} seconds.")
            break
        except requests.exceptions.RequestException:
            time.sleep(1.0)
            
    if not server_ready:
        print("Error: Server process is still running but did not become responsive after 10s.")
        log_file.close()
        if os.path.exists("server_test.log"):
            with open("server_test.log", "r") as f:
                print("Server Logs:")
                print(f.read())
        sys.exit(1)
        
    base_url = "http://127.0.0.1:8089"
    
    try:
        # Test 1: Fetch collections list (should be empty initially)
        print("Test 1: Fetching initial collections...")
        resp = requests.get(f"{base_url}/api/collections")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
        collections = resp.json()
        assert len(collections) == 0, f"Expected 0 collections, got {len(collections)}"
        print("  Success: Initial collections empty.")

        # Test 2: Create a collection
        print("Test 2: Creating a collection...")
        payload_col = {"name": "Shopping Items"}
        resp = requests.post(f"{base_url}/api/collections", json=payload_col)
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}"
        col_data = resp.json()
        col_id = col_data["id"]
        assert col_data["name"] == "Shopping Items"
        print(f"  Success: Collection created with ID {col_id}.")

        # Test 3: Create shortened URL inside this collection
        print("Test 3: Shortening URL inside collection with smart share check...")
        # Target is flipkart
        payload_url = {
            "long_url": "https://www.flipkart.com/shirts-men",
            "collection_id": col_id
        }
        resp = requests.post(f"{base_url}/api/shorten", json=payload_url)
        assert resp.status_code == 201, f"Expected 201, got {resp.status_code}"
        link_data = resp.json()
        short_code = link_data["short_code"]
        assert link_data["collection_id"] == col_id
        assert link_data["collection_name"] == "Shopping Items"
        
        # Verify base URL is used in short URL
        assert link_data["short_url"].startswith("https://test-tunnel.ngrok-free.app")
        
        # Verify smart share message
        expected_msg = f"Check out this link on Flipkart: https://test-tunnel.ngrok-free.app/{short_code}"
        assert link_data["share_message"] == expected_msg, f"Expected '{expected_msg}', got '{link_data['share_message']}'"
        print(f"  Success: URL generated in folder. Smart share matches: '{link_data['share_message']}'")

        # Test 4: Retrieve URLs list and verify collection mapping
        print("Test 4: Checking GET /api/urls response metadata...")
        resp = requests.get(f"{base_url}/api/urls")
        urls = resp.json()
        assert len(urls) == 1
        assert urls[0]["collection_name"] == "Shopping Items"
        print("  Success: URL is grouped in 'Shopping Items' list representation.")

        # Test 5: Verify collection counts
        print("Test 5: Checking collection link counts...")
        resp = requests.get(f"{base_url}/api/collections")
        cols = resp.json()
        assert cols[0]["link_count"] == 1
        print("  Success: Folder counts 1 active link.")

        # Test 6: Cascade delete verification
        print("Test 6: Deleting collection and verifying cascade delete of links...")
        resp = requests.delete(f"{base_url}/api/collections/{col_id}")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
        
        # Check URLs list again (should be empty now!)
        resp = requests.get(f"{base_url}/api/urls")
        urls = resp.json()
        assert len(urls) == 0, f"Expected 0 links after collection delete, got {len(urls)}"
        print("  Success: Deleting collection cascade-deleted the inner links!")

        print("\nAll integration tests passed successfully!")
        
    except Exception as e:
        print(f"\nTest failed: {e}")
        if os.path.exists("server_test.log"):
            with open("server_test.log", "r") as f:
                print("Server logs during failure:")
                print(f.read())
        raise e
    finally:
        print("Stopping test server...")
        server_process.terminate()
        try:
            server_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_process.kill()
            
        try:
            log_file.close()
            if os.path.exists("server_test.log"):
                os.remove("server_test.log")
        except Exception:
            pass
        
        # Cleanup test DB files
        if os.path.exists("test_url_shortener.db"):
            try:
                os.remove("test_url_shortener.db")
            except Exception:
                pass

if __name__ == "__main__":
    run_tests()
