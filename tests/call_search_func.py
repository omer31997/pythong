from database import get_session
from main import search_patient
import traceback

with get_session() as session:
    try:
        result = search_patient(passport_no="AB123456", db=session)
        print("Result:", result)
    except Exception:
        print("Exception when calling search_patient:")
        traceback.print_exc()
