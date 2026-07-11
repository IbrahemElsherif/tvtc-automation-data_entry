"""TVTC training-report backend API package.

A FastAPI service that wraps the Selenium automation from student_report.py:
given a student ID, diploma and name, it drives the TVTC portal, captures the
training-record report, and returns it. See app.main for the HTTP surface.
"""

__all__ = ["__version__"]

__version__ = "1.0.0"
