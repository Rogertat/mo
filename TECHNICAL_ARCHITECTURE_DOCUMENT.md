# Technical Architecture Document (TAD)
## Accelerator XDR Web Application

**Version:** 2.0.0  
**Date:** 2025  
**Author:** Xelera Team  
**Status:** Production Ready

---

## 1. Introduction & Overview

This document outlines the technical architecture for Accelerator XDR Web Application, a comprehensive analytics tag management and validation platform. The system is built as a modern web application with a React/TypeScript frontend (Next.js) and FastAPI backend, integrated with MySQL/PostgreSQL for data persistence, Adobe Launch for automated tag deployment, and Playwright for browser-based validation. The architecture is designed to provide scalable, secure, and maintainable analytics lifecycle management with automated workflows, intelligent validation, and seamless third-party integrations. The platform bridges business requirements (XDR - eXperience Data Requirements) to automated tag deployment and validation, eliminating manual developer intervention while maintaining enterprise-grade reliability and auditability.

**Key Value Proposition**: "From business goals to live tags — seamless, consistent, and developer-free analytics tagging"

---

## 2. High-Level Architecture Diagram (Conceptual)

Accelerator XDR follows a three-tier architecture pattern with clear separation between presentation, business logic, and data layers:

```
+------------------+       +------------------+       +------------------+       +------------------+
|   Web Browser    | <---> |  Next.js Frontend| <---> |  FastAPI Backend | <---> |   MySQL|
|  (User Client)   |       |  (TypeScript)    |       |   (Python)       |       |   (Database)     |
+------------------+       +------------------+       +------------------+       +------------------+
                                      |                         |                          |
                                      |                         |                          |
                                      |                         v                          |
                                      |                 +------------------+               |
                                      |                 |  Adobe Launch    |               |
                                      |                 |     API          |               |
                                      |                 +------------------+               |
                                      |                                                  |
                                      |                 +------------------+               |
                                      |                 |  Adobe IMS      |               |
                                      |                 |   (OAuth 2.0)   |               |
                                      |                 +------------------+               |
                                      |                                                  |
                                      |                 +------------------+               |
                                      |                 |  Celery Workers |               |
                                      |                 | (Background Jobs)|               |
                                      |                 +------------------+               |
                                      |                         |                          |
                                      |                         v                          |
                                      |                 +------------------+               |
                                      |                 |  Redis          |               |
                                      |                 | (Message Broker)|               |
                                      |                 +------------------+               |
                                      |                                                  |
                                      |                 +------------------+               |
                                      |                 |  Playwright      |               |
                                      |                 | (Browser Auto)  |               |
                                      |                 +------------------+               |
```

---

## 3. Component Breakdown & Responsibilities

Each component in the Accelerator XDR architecture plays a distinct and crucial role in delivering the platform's functionality.

### 3.1. Backend (FastAPI - Python)

* **Role:** Serves as the core business logic layer, handling all API requests, data processing, workflow orchestration, and third-party integrations. FastAPI provides high-performance asynchronous request handling and automatic API documentation.

* **Key Components:**
  * **Main API Server (`app.py`):** FastAPI application with 100+ REST endpoints for project management, XDR goal definition, auto-tag configuration, validation workflows, and system administration.
  * **Database Layer (`database.py`, `models.py`):** SQLModel ORM models and database operations classes for all entities (projects, users, goals, KPIs, autotag configs, audits, activity logs).
  * **Auto-Tag Service (`services/autotag_main.py`):** Comprehensive service for automated Adobe Launch property creation, extension installation, data element generation, and rule/component creation based on XDR specifications.
  * **Adobe AEP Integration (`app.py` - Adobe Services):** Handles automated creation of Adobe Launch properties with platform-specific configurations, extension management, and OAuth 2.0 authentication with Adobe IMS.
  * **Audit Services (`services/comprehensive_audit_service.py`, `services/analytics_presence_service.py`):** Automated website auditing with multi-depth crawling, analytics detection, form tracking, CTA tracking, scroll depth analysis, and 404 error tracking.
  * **Tracking Engines (`services/form_tracking_engine.py`, `services/cta_tracking_engine.py`, `services/page404_tracking_engine.py`, `services/scroll_depth_analyzer.py`):** Specialized engines for tracking different types of user interactions and page events.
  * **URL Crawler Service (`services/url_crawler.py`):** Website URL discovery and depth-based crawling with link extraction and sitemap parsing.
  * **WebSocket Manager (`websocket_manager.py`):** Real-time bidirectional communication for progress updates during auto-tag implementation and audit processes.
  * **Notification Service:** Manages in-app and email notifications for workflow events, audit completion, and system alerts.
  * **Response Logger (`response_logger.py`):** Comprehensive logging system for API requests and responses with file-based storage and retrieval.

* **Key Features:**
  * RESTful API with automatic OpenAPI/Swagger documentation.
  * JWT-based authentication with role-based access control.
  * Asynchronous request handling for improved performance.
  * Database connection pooling with SQLModel for efficient resource management.
  * Background job processing with Celery for long-running operations (audits, scans).
  * WebSocket support for real-time progress updates.
  * Comprehensive error handling and logging throughout the application.
  * Playwright integration for browser automation and website validation.

* **Integration:** The backend communicates with MySQL/PostgreSQL for data persistence, Adobe Launch API for property and rule creation, Adobe IMS for OAuth authentication, Redis for Celery message broker and caching, and Playwright for browser automation.

### 3.2. Frontend (Next.js + React + TypeScript + Vite)

* **Role:** Provides the user interface layer, delivering a modern, responsive web application with intuitive workflows and real-time updates. Built with Next.js for server-side rendering and React for component-based architecture with TypeScript for type safety.

* **Key Components:**
  * **Page Components (`app/`):** Complete page implementations for dashboard, project creation wizard, XDR goal definition, auto-tag configuration, XRapper validation, comprehensive audit, and user settings.
  * **UI Component Library:** Integration of Shadcn UI component library built on Radix UI primitives for consistent, accessible, and modern design.
  * **State Management:** TanStack Query (React Query) for server state management, React Context API for global state (authentication, project data, notifications), and React Hook Form for form state.
  * **API Services (`lib/`):** TypeScript services for backend API communication with type-safe interfaces and error handling.
  * **Custom Hooks (`hooks/`):** Reusable React hooks for data fetching, WebSocket connections, notifications, and form management.
  * **Routing:** Next.js App Router for file-based routing with server-side rendering, static generation, and protected routes based on user authentication.

* **Key Features:**
  * Responsive design supporting mobile, tablet, and desktop viewports.
  * Real-time notification system with WebSocket integration for progress updates.
  * Multi-step form wizard with draft saving and auto-save functionality.
  * Advanced data tables with filtering, sorting, search, and bulk operations.
  * Interactive charts and dashboards using Recharts library.
  * Form validation with Zod schemas and comprehensive error handling.
  * Server-side rendering (SSR) and static site generation (SSG) for improved performance.
  * Code splitting and lazy loading for optimized bundle sizes.

* **Integration:** The frontend communicates with the FastAPI backend via REST API calls and WebSocket connections, handles JWT token management for authentication, and integrates with Adobe Launch for property management workflows.

### 3.3. Database (MySQL/PostgreSQL)

* **Role:** Serves as the persistent data store for all platform entities, relationships, and historical data. MySQL/PostgreSQL provides ACID compliance, robust indexing, and excellent performance for complex queries.

* **Key Tables:**
  * **Project Management:** `projects` - Project records with domain URLs, industry, platform, analytics tool, and status tracking (xdr_status, tagxpert_status, validate_status).
  * **User Management:** `users` - User accounts with role-based access control and authentication.
  * **XDR Management:** `goals` - Business goals linked to projects; `kpi_categories` - KPI category definitions; `kpi_goals` - KPI goal definitions; `map_goal_kpi` - Many-to-many mapping between goals and KPIs.
  * **Auto-Tag Configuration:** `autotag_configs` - Auto-tag configuration records with Adobe property IDs, XDR config JSON, and implementation status.
  * **Audit Records:** `audits` - Comprehensive audit records with type, status, depth level, and results JSON; `audit_logs` - Detailed audit log entries; `audit_session_logs` - Session-based audit logs.
  * **Analytics Presence:** `analytics_presence_audits` - Quick scan results for analytics tool detection.
  * **Industries:** `industries` - Industry definitions with active status flags.
  * **Project Details:** `project_complete_details` - Extended project information with JSON columns for flexible data storage.
  * **Activity Logs:** `activity_logs` - Complete audit trail of all system actions (future implementation).

* **Key Features:**
  * Connection pooling with SQLModel (configurable pool_size and max_overflow) for efficient connection management.
  * Comprehensive indexing on frequently queried columns (project IDs, user emails, status fields, dates, foreign keys).
  * JSON columns for flexible storage of XDR configurations, audit results, and metadata.
  * Timestamp tracking with automatic created_at and updated_at fields.
  * Soft delete support with is_active flags for data retention and audit purposes.
  * Foreign key relationships ensuring data integrity across related tables.

* **Integration:** Database is accessed exclusively through SQLModel ORM layer, ensuring type safety and preventing SQL injection vulnerabilities. Database migrations are managed through Alembic for schema versioning and updates.

### 3.4. Adobe Launch Integration

* **Role:** Provides automated deployment of approved analytics tags to Adobe Launch, eliminating manual rule creation and ensuring consistent configuration across all properties.

* **Key Components:**
  * **Adobe Authentication Service (`app.py` - AdobeAuthService):** OAuth 2.0 authentication with Adobe IMS for secure API access, with automatic token refresh and in-memory caching.
  * **Adobe Property Service (`app.py` - AdobePropertyService):** Creates Adobe Launch properties with domain validation, platform-specific configuration, and standardized naming convention (`01|{domain}|{platform}`).
  * **Adobe Extension Service (`app.py` - AdobeExtensionService):** Handles automated installation of required extensions (Adobe Client Data Layer, Common Analytics Plugins, Adobe Analytics) with retry logic and batch processing.
  * **Auto-Tag Implementation Engine (`services/autotag_main.py`):** Complete workflow for property creation, extension installation, data element generation, rule creation, and environment setup based on XDR specifications.

* **Key Features:**
  * OAuth 2.0 authentication with Adobe IMS for secure API access.
  * Automatic access token refresh and caching to minimize API calls.
  * Platform-specific property creation with proper domain validation.
  * Predefined extension templates with configurable settings.
  * Batch extension creation with retry mechanisms for failed operations.
  * Rule naming conventions for easy identification and management.
  * Error handling with detailed logging and manual fallback options.
  * Support for multiple environments (development, staging, production).

* **Integration:** Adobe Launch API is accessed via REST endpoints using authenticated requests. Configuration (API keys, company ID, IMS org) is stored in environment variables and loaded dynamically at runtime. The integration supports both property creation and extension management workflows.

### 3.5. Background Jobs & Task Processing (Celery + Redis)

* **Role:** Executes scheduled and asynchronous tasks for audits, scans, and long-running operations without blocking the main API server.

* **Key Scheduled Jobs:**
  * **Audit Processing:** Website crawling and comprehensive analysis with configurable depth levels.
  * **Analytics Scanning:** Quick detection of analytics tools and configurations on websites.
  * **Auto-Tag Implementation:** Background processing of Adobe Launch property and rule creation.
  * **Export Generation:** Report generation and data export tasks.

* **Key Features:**
  * Celery distributed task queue for scalable background processing.
  * Redis as message broker and result backend.
  * Task status tracking and progress monitoring.
  * Error handling and retry logic for failed tasks.
  * Comprehensive logging of all task executions.
  * WebSocket integration for real-time progress updates to frontend.

* **Integration:** Celery workers run as separate processes, executing tasks asynchronously. Redis serves as the message broker for task distribution and result storage. Tasks are triggered via API endpoints and progress is communicated to clients via WebSocket connections.

### 3.6. Browser Automation (Playwright)

* **Role:** Provides browser-based automation for website validation, auditing, and analytics detection without requiring manual browser interaction.

* **Key Components:**
  * **URL Crawler:** Automated website crawling with depth-based URL discovery.
  * **Analytics Detection:** JavaScript execution and network request interception for analytics tool detection.
  * **Form Tracking:** Automated form interaction and submission tracking.
  * **CTA Tracking:** Call-to-action button click tracking and validation.
  * **Scroll Depth Analysis:** Automated scroll behavior simulation and measurement.
  * **404 Error Detection:** Automated 404 error page detection and tracking.

* **Key Features:**
  * Multi-browser support (Chromium, Firefox, WebKit) via Playwright.
  * Screenshot capture for visual validation.
  * Network request interception and analysis.
  * JavaScript execution for analytics detection.
  * Automated interaction simulation (clicks, scrolls, form submissions).
  * Headless browser operation for server-side execution.

* **Integration:** Playwright is integrated into audit services and tracking engines, executing browser automation tasks triggered by API endpoints. Results are stored in the database and communicated to clients via WebSocket for real-time updates.

### 3.7. WebSocket Communication

* **Role:** Provides real-time bidirectional communication for progress updates during long-running operations (auto-tag implementation, audits, scans).

* **Key Components:**
  * **WebSocket Manager (`websocket_manager.py`):** Connection management per session with authentication and message broadcasting.
  * **WebSocket Routes (`routers/websocket_routes.py`):** Endpoint handlers for different WebSocket channels (autotag, audit, scan).
  * **Frontend WebSocket Hooks:** Custom React hooks for WebSocket connection management and message handling.

* **Key Features:**
  * Per-session connection management with unique channel IDs.
  * Client authentication via JWT tokens.
  * Message broadcasting to connected clients.
  * Automatic reconnection handling on disconnect.
  * Progress update messages with structured JSON format.
  * Graceful disconnection handling and cleanup.

* **Integration:** WebSocket server runs within the FastAPI application, handling connections alongside REST API endpoints. Frontend clients establish WebSocket connections for real-time updates during long-running operations.

---

## 4. Data Flow

1. **Project Creation Flow:**
   * User completes multi-step project creation wizard in Next.js frontend, with data captured in local state and draft saving capability.
   * Frontend sends project creation request to FastAPI backend via REST API with JWT authentication.
   * Backend validates request, checks user permissions, auto-detects industry from domain, and creates project record in MySQL/PostgreSQL.
   * Background task is triggered for quick analytics scan using Playwright to detect existing analytics tools on the website.
   * Scan results are stored in database and real-time updates are sent to frontend via WebSocket.
   * Project is created with initial status values (xdr_status: 0, tagxpert_status: 0, validate_status: 0).
   * User is redirected to project dashboard with scan results and options to proceed with XDR definition or full audit.

2. **XDR Goal Definition Flow:**
   * User navigates to XDR module and selects a project.
   * Frontend loads available goals, KPI categories, and KPI goals from backend API.
   * User creates or selects business goals and maps them to KPI categories.
   * User selects specific KPIs for each category and maps them to metrics and dimensions.
   * User maps KPIs to analytics events and reviews complete XDR structure.
   * Frontend sends XDR configuration to backend API for validation and storage.
   * Backend saves XDR structure to database in JSON format (xdr_excel_json column).
   * XDR status is updated (xdr_status: 100) and project is ready for auto-tag implementation.

3. **Auto-Tag Implementation Flow:**
   * User navigates to auto-tag module and selects project with completed XDR.
   * Frontend loads XDR configuration from database and displays configuration form.
   * User provides Adobe Launch credentials (API key, client secret, company ID, IMS org).
   * Frontend sends implementation request to backend with credentials and XDR config.
   * Backend validates XDR structure and Adobe credentials.
   * Backend authenticates with Adobe IMS using OAuth 2.0 and obtains access token.
   * Adobe Launch property is created with domain and platform information.
   * Required extensions are installed (Adobe Client Data Layer, Common Analytics Plugins, Adobe Analytics).
   * Data elements are created from XDR specifications.
   * Rules and components are created (Page Load Rules, Click Rules, Form Rules, Custom Event Rules).
   * Environments are set up (Development, Staging, Production).
   * Progress updates are sent to frontend via WebSocket in real-time.
   * Implementation status is tracked in database (autotag_configs table).
   * Upon completion, implementation results and audit log are stored and displayed to user.

4. **Validation Flow (XRapper):**
   * User navigates to XRapper module and selects project.
   * User enters URL(s) to validate and selects validation depth level.
   * Frontend sends validation request to backend API.
   * Backend creates validation session and triggers Celery task for website crawling.
   * Playwright browser automation crawls website URLs based on depth level.
   * Analytics detection engine analyzes each page for analytics tool presence and configuration.
   * Form tracking engine detects and validates form interactions.
   * CTA tracking engine detects and validates call-to-action buttons.
   * Scroll depth analyzer simulates scroll behavior and measures engagement.
   * 404 error tracker detects and logs broken links.
   * Results are aggregated and stored in database (audits, audit_logs tables).
   * Real-time progress updates are sent to frontend via WebSocket.
   * Validation results are displayed with detailed analysis, errors, and recommendations.

5. **Comprehensive Audit Flow:**
   * User navigates to audit module and selects project.
   * User configures audit parameters (depth level, audit type, URL scope).
   * Frontend sends audit request to backend API.
   * Backend creates audit record and triggers comprehensive audit Celery task.
   * URL crawler discovers all website URLs based on depth and scope.
   * For each URL, multiple audit engines execute in parallel:
     * Analytics presence detection
     * Advanced analytics validation
     * Form tracking analysis
     * CTA tracking analysis
     * Scroll depth measurement
     * 404 error detection
   * Results are aggregated per URL and overall audit summary is generated.
   * Audit results are stored in database with JSON format for flexible data storage.
   * Real-time progress updates are sent to frontend via WebSocket.
   * Audit results are displayed with tabular data, charts, filtering, and export options.

---

## 5. Tech Stack & Justification

### 5.1. Backend Technologies

* **FastAPI:** Chosen for high performance (comparable to Node.js and Go), automatic API documentation via OpenAPI/Swagger, native async/await support, excellent type hints with Pydantic validation, and rapid development capabilities. Enables building production-ready APIs with minimal boilerplate code.

* **SQLModel:** Modern ORM built on SQLAlchemy and Pydantic, providing type safety, prevents SQL injection, simplifies database operations, and enables database-agnostic code. Combines the best of SQLAlchemy's power with Pydantic's validation.

* **MySQL/PostgreSQL:** Selected for ACID compliance, robust indexing capabilities, JSON column support for flexible data storage (XDR configs, audit results), and excellent performance for complex queries. Industry-standard relational databases with strong community support and proven scalability.

* **Celery:** Distributed task queue for background job processing, enabling scalable asynchronous task execution without blocking the main API server. Supports multiple message brokers (Redis, RabbitMQ) and provides task retry, scheduling, and monitoring capabilities.

* **Redis:** In-memory data store serving as Celery message broker and result backend. Provides fast caching capabilities and session storage. Lightweight and highly performant for real-time data needs.

* **Playwright:** Modern browser automation framework providing reliable cross-browser testing and automation. Chosen over Selenium for better performance, modern API, and built-in waiting mechanisms. Supports Chromium, Firefox, and WebKit browsers.

* **PyJWT & Passlib:** Industry-standard libraries for JWT token generation/validation and secure password hashing (bcrypt). Provides robust authentication and authorization capabilities with configurable token expiration and refresh mechanisms.

* **httpx:** Modern async HTTP client for making API requests to external services (Adobe Launch API). Provides better performance than requests library for async operations and supports HTTP/2.

### 5.2. Frontend Technologies

* **Next.js 16:** Modern React framework providing server-side rendering (SSR), static site generation (SSG), and excellent developer experience. Chosen for built-in routing, API routes, image optimization, and performance optimizations. App Router provides file-based routing with improved performance.

* **React 18:** Modern, component-based UI library with excellent ecosystem, strong community support, and efficient virtual DOM rendering. Enables reusable components and maintainable code structure with hooks for state and side effects.

* **TypeScript 5:** Provides type safety, improved developer experience with IDE autocomplete, and early error detection. Reduces bugs and improves code maintainability, especially important for large-scale applications with complex data structures.

* **Vite 6:** Next-generation build tool providing fast development server startup and hot module replacement. Significantly faster than Webpack for development workflows and provides optimized production builds.

* **Tailwind CSS 3.4:** Utility-first CSS framework enabling rapid UI development with consistent design system. Reduces CSS bundle size and improves maintainability with purging of unused styles.

* **Shadcn UI:** Accessible component library built on Radix UI primitives, providing high-quality, customizable components without vendor lock-in. Components are copied into the project, allowing full customization.

* **TanStack Query (React Query) 5.81:** Powerful data synchronization library for React, providing server state management, caching, background updates, and optimistic updates. Eliminates the need for manual loading states and error handling.

* **React Hook Form 7.54:** Performant form library with minimal re-renders and excellent TypeScript support. Integrates seamlessly with Zod for schema validation.

* **Zod 3.24:** TypeScript-first schema validation library providing runtime type checking and type inference. Enables sharing validation logic between frontend and backend.

* **Recharts 2.15:** Lightweight charting library built on D3.js, providing responsive charts with excellent React integration. Chosen for its simplicity and React-friendly API.

### 5.3. Integration Technologies

* **Adobe Launch API:** RESTful API for programmatic property and rule creation and management. OAuth 2.0 authentication ensures secure access to Adobe Launch properties. Provides comprehensive control over tag management without manual intervention.

* **WebSocket (websockets 11.0):** Real-time bidirectional communication protocol for progress updates during long-running operations. Enables instant feedback to users without polling, improving user experience significantly.

* **Playwright:** Browser automation framework for website validation and auditing. Provides reliable, fast, and maintainable browser automation with support for multiple browsers and modern web features.

---

## 6. Security, Scalability, and Maintainability Considerations

### 6.1. Security

* **Authentication & Authorization:**
  * JWT tokens with configurable expiration (default 180 minutes) for secure session management.
  * Role-based access control enforced at both API and UI levels.
  * Password hashing using bcrypt with automatic salt generation via Passlib.
  * OAuth 2.0 integration with Adobe IMS for secure third-party authentication.

* **Data Protection:**
  * API credentials stored securely in environment variables with encryption at rest (database-level).
  * SQL injection prevention through SQLModel ORM parameterized queries.
  * CORS configuration to restrict frontend-backend communication to whitelisted origins.
  * Input validation using Pydantic models and Zod schemas to prevent malicious data injection.
  * HTTPS enforcement for all API communication in production.

* **Audit & Compliance:**
  * Complete activity logging of all user actions with timestamps and user identification.
  * Soft delete functionality for data retention and audit trail preservation.
  * Comprehensive error logging for security incident investigation.
  * Response logging system for API request/response auditing.

* **API Security:**
  * Request ID middleware for request tracking and correlation.
  * Global exception handlers preventing information leakage in error messages.
  * Rate limiting capabilities (future implementation) for DDoS protection.
  * WebSocket authentication via JWT token validation.

### 6.2. Scalability

* **Database:**
  * Connection pooling (configurable pool_size and max_overflow) for efficient connection management.
  * Comprehensive indexing on frequently queried columns for fast query performance.
  * Database query optimization with proper JOIN strategies and query planning.
  * JSON columns for flexible schema without requiring schema migrations for new fields.
  * Read replica support for read-heavy operations (future implementation).

* **Application:**
  * Asynchronous request handling in FastAPI for high concurrency.
  * Stateless API design enabling horizontal scaling across multiple server instances.
  * Background job processing with Celery for non-blocking operations.
  * WebSocket connection management with per-session isolation.
  * Caching strategy with Redis for frequently accessed data.

* **Frontend:**
  * Code splitting and lazy loading for optimized bundle sizes.
  * Server-side rendering (SSR) and static site generation (SSG) for improved performance and SEO.
  * Efficient state management to minimize unnecessary re-renders.
  * CDN-ready static asset deployment for fast global content delivery.
  * Image optimization via Next.js Image component.

* **Background Processing:**
  * Distributed task queue with Celery enabling horizontal scaling of workers.
  * Task prioritization and routing for different task types.
  * Result backend for task result storage and retrieval.
  * Monitoring and health checks for worker processes.

### 6.3. Maintainability

* **Code Organization:**
  * Modular architecture with clear separation of concerns (API routes, services, database, integrations).
  * Service layer abstraction for business logic separation from API endpoints.
  * Reusable component library in frontend for consistent UI patterns.
  * Utility functions and helpers organized by functionality.

* **Documentation:**
  * Automatic API documentation via FastAPI OpenAPI/Swagger integration.
  * Comprehensive code comments and docstrings throughout codebase.
  * Database schema documentation through SQLModel models and Alembic migration files.
  * Technical architecture documentation (this document) for system overview.

* **Testing:**
  * Pytest framework for unit and integration testing in backend.
  * Jest framework for unit and component testing in frontend.
  * Test coverage tracking with pytest-cov and Jest coverage reports.
  * Comprehensive test suite for critical workflows (project creation, XDR definition, auto-tag implementation, validation).

* **Version Control:**
  * Database migrations with Alembic for schema versioning and updates.
  * Git-based version control for code changes.
  * Environment-specific configuration management via environment variables.
  * Semantic versioning for API and application releases.

* **Error Handling:**
  * Comprehensive exception handling throughout the application.
  * Structured error responses with appropriate HTTP status codes.
  * Error logging with context for debugging and monitoring.
  * Graceful degradation for non-critical failures.

### 6.4. Deployment & Environment Setup

* **Backend Deployment:**
  * Uvicorn ASGI server for production FastAPI deployment with multiple workers.
  * Environment variable configuration for database URLs, API keys, and service endpoints.
  * Docker containerization support for consistent deployment across environments.
  * Health check endpoints for monitoring and load balancer integration.
  * Graceful shutdown handling for in-flight requests.

* **Frontend Deployment:**
  * Next.js build process generates optimized production bundles with code splitting.
  * Static file hosting on web server or CDN for optimal performance.
  * Environment-specific API URL configuration.
  * Server-side rendering (SSR) for dynamic content and SEO optimization.

* **Database:**
  * MySQL/PostgreSQL server with automated backups and point-in-time recovery.
  * Connection string configuration via environment variables.
  * Migration execution via Alembic CLI for schema updates.
  * Database connection pooling configuration for optimal performance.

* **Background Workers:**
  * Celery worker processes running as separate services.
  * Redis as message broker and result backend.
  * Worker monitoring and health checks.
  * Task retry and error handling configuration.

* **Development Environment:**
  * Local development setup with SQLite for database (optional).
  * Hot reload for both frontend and backend during development.
  * Concurrent development server startup scripts.
  * Environment variable templates (`.env.example`) for configuration.

This technical architecture provides a comprehensive foundation for Accelerator XDR Web Application, ensuring scalability, security, and maintainability while enabling rapid feature development and deployment. The system is designed to handle enterprise-scale analytics tag management with automated workflows, real-time monitoring, and comprehensive validation capabilities.

---

**Document Control:**

**Version History:**
- Version 1.0.0: Initial TAD creation
- Version 2.0.0: Comprehensive update following Media Optimizer TAD structure

**Review Status:** ✅ Approved for Reference

**Next Review Date:** Quarterly

---

**End of Technical Architecture Document**
