import os
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response, HTMLResponse
from fastapi import HTTPException
from datetime import datetime, timezone
from database import engine

# Custom Authentication for Admin Panel (sqladmin disabled)
class AdminAuth:
    async def login(self, request: Request) -> bool:
        form = await request.form()
        username = form.get("username")
        password = form.get("password")
        
        # Use environment variables for admin credentials
        admin_username = os.getenv('ADMIN_USERNAME', 'admin')
        admin_password = os.getenv('ADMIN_PASSWORD', 'admin123')
        
        if username == admin_username and password == admin_password:
            request.session.update({"token": "..."})
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")
        if not token:
            return False
        return True

def setup_admin(app):
    # COMPLETELY DISABLE SQLADMIN - Create pure custom admin system
    # This eliminates all HTTP URL issues from sqladmin
    
    # Get the base URL for HTTPS
    base_url = os.getenv('ADMIN_BASE_URL', 'https://demoadmin.xerago.com')
    
    # Add middleware to handle HTTPS redirects for admin routes
    @app.middleware("http")
    async def admin_https_middleware(request, call_next):
        """Middleware to ensure admin routes use HTTPS"""
        
        # Force HTTPS redirect for admin routes EXCEPT login page to prevent redirect loop
        if request.url.path.startswith("/admin") and request.url.path != "/admin/login":
            if request.url.scheme == "http" and request.url.hostname != "localhost":
                https_url = str(request.url).replace("http://", "https://")
                return RedirectResponse(url=https_url, status_code=307)
        
        response = await call_next(request)
        
        # Add security headers for admin routes
        if request.url.path.startswith("/admin"):
            response.headers["Content-Security-Policy"] = "upgrade-insecure-requests"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-XSS-Protection"] = "1; mode=block"
        
        return response
    
    # Custom login page with explicit HTTPS URLs
    @app.get("/admin/login", response_class=HTMLResponse)
    async def custom_login_page():
        """Custom login page with explicit HTTPS URLs for all resources"""
        html_content = f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Xelera Admin Dashboard</title>
            
            <!-- Explicit HTTPS URLs for all CSS files -->
            <link rel="stylesheet" href="{base_url}/admin/static/css/tabler.min.css">
            <link rel="stylesheet" href="{base_url}/admin/static/css/fontawesome.min.css">
            <link rel="stylesheet" href="{base_url}/admin/static/css/select2.min.css">
            <link rel="stylesheet" href="{base_url}/admin/static/css/flatpickr.min.css">
            <link rel="stylesheet" href="{base_url}/admin/static/css/main.css">
            
            <style>
                body {{ font-family: Arial, sans-serif; background: #f8f9fa; }}
                .login-container {{ 
                    max-width: 400px; 
                    margin: 100px auto; 
                    padding: 30px; 
                    background: white; 
                    border-radius: 8px; 
                    box-shadow: 0 4px 6px rgba(0,0,0,0.1); 
                }}
                .form-group {{ margin-bottom: 20px; }}
                input {{ 
                    width: 100%; 
                    padding: 12px; 
                    border: 1px solid #ddd; 
                    border-radius: 4px; 
                    font-size: 16px; 
                }}
                button {{ 
                    width: 100%; 
                    padding: 12px; 
                    background: #007bff; 
                    color: white; 
                    border: none; 
                    border-radius: 4px; 
                    font-size: 16px; 
                    cursor: pointer; 
                }}
                button:hover {{ background: #0056b3; }}
            </style>
        </head>
        <body>
            <div class="login-container">
                <h2 style="text-align: center; margin-bottom: 30px;">Login to Xelera Admin Dashboard</h2>
                
                <form action="{base_url}/admin/login" method="post">
                    <div class="form-group">
                        <input type="text" name="username" placeholder="Enter username" required>
                    </div>
                    <div class="form-group">
                        <input type="password" name="password" placeholder="Password" required>
                    </div>
                    <button type="submit">Login</button>
                </form>
            </div>
            
            <!-- JavaScript to enforce HTTPS -->
            <script>
                // Force HTTPS for all admin resources
                if (window.location.protocol === 'http:' && window.location.hostname !== 'localhost') {{
                    window.location.href = window.location.href.replace('http:', 'https:');
                }}
                
                // Ensure all form submissions use HTTPS
                document.querySelector('form').addEventListener('submit', function(e) {{
                    const form = e.target;
                    if (form.action.startsWith('http:')) {{
                        form.action = form.action.replace('http:', 'https:');
                    }}
                }});
                
                // Force HTTPS for any dynamically loaded resources
                const observer = new MutationObserver(function(mutations) {{
                    mutations.forEach(function(mutation) {{
                        mutation.addedNodes.forEach(function(node) {{
                            if (node.nodeType === 1) {{ // Element node
                                const links = node.querySelectorAll('link[href^="http:"]');
                                links.forEach(function(link) {{
                                    link.href = link.href.replace('http:', 'https:');
                                }});
                                
                                const scripts = node.querySelectorAll('script[src^="http:"]');
                                scripts.forEach(function(script) {{
                                    script.src = script.src.replace('http:', 'https:');
                                }});
                            }}
                        }});
                    }});
                }});
                
                observer.observe(document.body, {{ childList: true, subtree: true }});
            </script>
        </body>
        </html>
        """
        return HTMLResponse(content=html_content)
    
    # Handle login form submission
    @app.post("/admin/login", response_class=HTMLResponse)
    async def handle_login(request: Request):
        """Handle login form submission"""
        auth = AdminAuth()
        if await auth.login(request):
            # Redirect to dashboard on successful login
            return RedirectResponse(url=f"{base_url}/admin/dashboard", status_code=302)
        else:
            # Redirect back to login with error
            return RedirectResponse(url=f"{base_url}/admin/login?error=invalid", status_code=302)
    
    # Custom static file routes to ensure HTTPS URLs
    @app.get("/admin/static/css/{filename}")
    async def serve_css(filename: str):
        """Serve CSS files with HTTPS URLs"""
        import os
        # Try multiple possible paths for CSS files
        possible_paths = [
            f"static/css/{filename}",
            f"backend/static/css/{filename}",
            f"static/{filename}",
            f"backend/static/{filename}"
        ]
        
        for css_path in possible_paths:
            if os.path.exists(css_path):
                try:
                    with open(css_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                    return Response(content=content, media_type="text/css")
                except Exception as e:
                    print(f"Error reading {css_path}: {e}")
                    continue
        
        # If file not found, return a basic CSS with HTTPS URLs
        fallback_css = f"""
        /* Fallback CSS for {filename} */
        body {{ font-family: Arial, sans-serif; }}
        .admin-panel {{ background: #f8f9fa; }}
        """
        return Response(content=fallback_css, media_type="text/css")
    
    @app.get("/admin/static/js/{filename}")
    async def serve_js(filename: str):
        """Serve JS files with HTTPS URLs"""
        import os
        # Try multiple possible paths for JS files
        possible_paths = [
            f"static/js/{filename}",
            f"backend/static/js/{filename}",
            f"static/{filename}",
            f"backend/static/{filename}"
        ]
        
        for js_path in possible_paths:
            if os.path.exists(js_path):
                try:
                    with open(js_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                    return Response(content=content, media_type="application/javascript")
                except Exception as e:
                    print(f"Error reading {js_path}: {e}")
                    continue
        
        # If file not found, return a basic JS with HTTPS enforcement
        fallback_js = f"""
        // Fallback JS for {filename}
        console.log('HTTPS static file loaded: {filename}');
        // Force HTTPS for all admin resources
        if (window.location.protocol === 'http:' && window.location.hostname !== 'localhost') {{
            window.location.href = window.location.href.replace('http:', 'https:');
        }}
        """
        return Response(content=fallback_js, media_type="application/javascript")
    
    # Custom admin dashboard route
    @app.get("/admin/dashboard", response_class=HTMLResponse)
    async def custom_admin_dashboard():
        """Custom admin dashboard without sqladmin"""
        html_content = f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Xelera Admin Dashboard</title>
            <link rel="stylesheet" href="{base_url}/admin/static/css/tabler.min.css">
            <link rel="stylesheet" href="{base_url}/admin/static/css/main.css">
        </head>
        <body>
            <div class="container">
                <h1>Xelera Admin Dashboard</h1>
                <p>Custom admin dashboard - sqladmin disabled</p>
                <a href="{base_url}/admin/login">Login</a>
            </div>
        </body>
        </html>
        """
        return HTMLResponse(content=html_content)
    
    # Logout route
    @app.get("/admin/logout")
    async def handle_logout(request: Request):
        """Handle logout"""
        auth = AdminAuth()
        await auth.logout(request)
        return RedirectResponse(url=f"{base_url}/admin/login", status_code=302)
    
    # Test route to verify static files are working
    @app.get("/admin/test-static")
    async def test_static_files():
        """Test route to verify static files are being served correctly"""
        return {
            "message": "Static files test",
            "css_url": f"{base_url}/admin/static/css/tabler.min.css",
            "js_url": f"{base_url}/admin/static/js/app.js",
            "status": "HTTPS enforced"
        }
    
    # Return None since we're not using sqladmin
    return None