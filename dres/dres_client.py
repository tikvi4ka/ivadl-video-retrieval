"""
Client for communicating with the DRES evaluation server
Credentials are loaded from the .env file in the project root.
"""

import os
import requests
from dotenv import load_dotenv

# Load DRES_USER, DRES_PASSWORD, DRES_BASE_URL from the .env file.
load_dotenv()

BASE_URL = os.getenv("DRES_BASE_URL", "https://vbs.videobrowsing.org")
USER = os.getenv("DRES_USER")
PASSWORD = os.getenv("DRES_PASSWORD")


def login():
    """
    Returns the session token (a string) that must be included in
    later requests to prove we're authenticated.
    """
    url = f"{BASE_URL}/api/v2/login"

    payload = {
        "username": USER,
        "password": PASSWORD,
    }

    print(f"Logging in to {url} as '{USER}'...")
    response = requests.post(url, json=payload)

    # error if the request failed (wrong password, server down, etc.)
    response.raise_for_status()

    data = response.json()
    print("Login response:", data)

    # use the session token to stay authenticated
    session_token = data.get("sessionId")
    print("Session token:", session_token)

    return session_token


def list_evaluations(session_token):
    """
    Returns the list of currently running evaluations.
    Each has an 'id' (evaluationID for submission) and a 'name'.
    """
    url = f"{BASE_URL}/api/v2/client/evaluation/list"

    # session token in as query param
    params = {"session": session_token}

    print(f"\nFetching evaluation list from {url}...")
    response = requests.get(url, params=params)
    response.raise_for_status()

    evaluations = response.json()
    print("Evaluations found:", evaluations)

    return evaluations


def get_evaluation_id(session_token, name_contains="IVADL"):

    #find the eval to submit to

    evals = list_evaluations(session_token)
    for ev in evals:
        if name_contains.lower() in ev["name"].lower():
            print(f"Using evaluation '{ev['name']}' (id={ev['id']})")
            return ev["id"]
    raise RuntimeError(f"No evaluation found containing '{name_contains}'")


def get_current_task(session_token, evaluation_id):
    """
    get info about the currently active task for the given evaluation
    Returns fields: name, taskGroup, taskType, duration
    """
    url = f"{BASE_URL}/api/v2/client/evaluation/currentTask/{evaluation_id}"
    params = {"session": session_token}

    response = requests.get(url, params=params)

    # No active task -> DRES returns 404 or empty. Treat that as NONE.
    if response.status_code == 404 or not response.text.strip():
        return {"type": "NONE"}

    response.raise_for_status()

    try:
        data = response.json()
    except Exception:
        return {"type": "NONE"}

    # Normalize a "type" field the GUI can read (KIS vs VQA)
    task_group = (data.get("taskGroup") or "").upper()
    task_type_raw = (data.get("taskType") or "")
    if "VQA" in task_group or "Question" in task_type_raw:
        data["type"] = "VQA"
    else:
        data["type"] = "KIS"

    return data


def submit(session_token, evaluation_id, video_id, start_ms, end_ms=None):
    """
    Submit an answer to DRES for KIS

    video_id : the video filename WITHOUT extension
    start_ms : start time of the found segment, in milliseconds
    end_ms   : end time in ms (defaults to start_ms if not given)
    """
    if end_ms is None:
        end_ms = start_ms

    url = f"{BASE_URL}/api/v2/submit/{evaluation_id}"
    params = {"session": session_token}

    #  a single answer set with one answer
    body = {
        "answerSets": [
            {
                "answers": [
                    {
                        "mediaItemName": video_id,  # filename without extension
                        "start": start_ms,  # ms
                        "end": end_ms,  # ms
                    }
                ]
            }
        ]
    }

    print(f"\nSubmitting to {url}")
    print("Body:", body)
    response = requests.post(url, params=params, json=body)
    print("Status code:", response.status_code)
    print("Response:", response.text)

    return response


def submit_vqa(session_token, evaluation_id, answer_text):
    """
    Submit an answer to DRES for a VQA task.
    """
    url = f"{BASE_URL}/api/v2/submit/{evaluation_id}"
    params = {"session": session_token}

    # VQA uses a "text" based answer format
    body = {
        "answerSets": [
            {
                "answers": [
                    {
                        "text": answer_text
                    }
                ]
            }
        ]
    }

    print(f"\nSubmitting VQA answer to {url}")
    response = requests.post(url, params=params, json=body)
    return response


if __name__ == "__main__":
    token = login()
    eval_id = get_evaluation_id(token)

    submit(token, eval_id, video_id="00001", start_ms=5000, end_ms=10000)
