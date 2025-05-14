# Installation and Usage Instructions

## Setting Up the Project Management API with FastAPI

### Prerequisites
- Python 3.7 or higher
- pip (Python package manager)

### Installation Steps

1. **Clone or download the repository to your local machine**

2. **Create a virtual environment (recommended)**
   ```bash
   python -m venv venv
   ```

3. **Activate the virtual environment**
   - On Windows:
     ```bash
     venv\Scripts\activate
     ```
   - On macOS/Linux:
     ```bash
     source venv/bin/activate
     ```

4. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

5. **Run the application**
   ```bash
   uvicorn main:app --reload
   ```
   The API will be available at http://127.0.0.1:8000/

6. **Access the automatic API documentation**
   - Swagger UI: http://127.0.0.1:8000/docs
   - ReDoc: http://127.0.0.1:8000/redoc

### API Endpoints

#### Get all projects
- **URL**: `/api/projects`
- **Method**: GET
- **Query Parameters**:
  - `owner`: Filter projects by owner
  - `type`: Filter projects by project type
- **Response Example**:
  ```json
  {
    "count": 6,
    "projects": [
      {
        "id": 1,
        "title": "Aircraft Traffic Analytics",
        "owner": "Ganesh",
        "created_date": "May 12, 2025",
        "xdr_status": 40,
        "tagxpert_status": 40,
        "project_type": "analytics"
      },
      // more projects...
    ]
  }
  ```

#### Get a specific project
- **URL**: `/api/projects/{project_id}`
- **Method**: GET
- **Response Example**:
  ```json
  {
    "id": 1,
    "title": "Aircraft Traffic Analytics",
    "owner": "Ganesh",
    "created_date": "May 12, 2025",
    "xdr_status": 40,
    "tagxpert_status": 40,
    "project_type": "analytics"
  }
  ```

#### Create a new project
- **URL**: `/api/projects`
- **Method**: POST
- **Request Body**:
  ```json
  {
    "title": "New Project Title",
    "owner": "Ganesh",
    "xdr_status": 0,
    "tagxpert_status": 0,
    "project_type": "analytics"
  }
  ```
- **Response**: Returns the created project

#### Update a project
- **URL**: `/api/projects/{project_id}`
- **Method**: PUT
- **Request Body** (all fields optional):
  ```json
  {
    "title": "Updated Title",
    "xdr_status": 75
  }
  ```
- **Response**: Returns the updated project

#### Delete a project
- **URL**: `/api/projects/{project_id}`
- **Method**: DELETE
- **Response**:
  ```json
  {
    "message": "Project deleted successfully"
  }
  ```

### Running Tests

To run the test suite:
```bash
pytest test_api.py -v
```

### Database Schema

The `ProjectDB` model contains the following fields:
- `id`: Integer, primary key
- `title`: String, project title (required)
- `owner`: String, project owner (defaults to "Ganesh")
- `created_date`: DateTime, when the project was created
- `xdr_status`: Integer, percentage value representing XDR status (0-100)
- `tagxpert_status`: Integer, percentage value representing TagXpert status (0-100)
- `project_type`: String, type of the project (e.g., analytics, tracker, portal)

### FastAPI Benefits

By using FastAPI instead of Flask, this implementation provides several advantages:

1. **Interactive Documentation**: Automatic Swagger UI and ReDoc documentation
2. **Type Validation**: Automatic request body validation using Pydantic models
3. **Better Performance**: FastAPI is built on Starlette and Uvicorn, which provide high performance
4. **Async Support**: Native support for async/await (though not used in this example)
5. **Dependency Injection**: Clean dependency management for database sessions
6. **OpenAPI**: Automatic OpenAPI schema generation

