// Auth service for handling authentication-related functionality

// Login function - in a real app, this would be an API call
export const login = async (email, password) => {
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 500));
    
    // Static credentials check
    if (email === 'sdr@xerago.com' && password === '123456') {
      const authToken = 'demo-token-123456';
      const user = {
        name: 'Admin',
        email,
        role: 'admin'
      };
      
      return { 
        success: true, 
        data: { 
          token: authToken, 
          user 
        } 
      };
    }
    
    return { 
      success: false, 
      error: 'Invalid email or password' 
    };
  };
  
  // Check if user is authenticated
  export const isAuthenticated = () => {
    const authToken = localStorage.getItem('authToken');
    return !!authToken;
  };
  
  // Logout function
  export const logout = () => {
    localStorage.removeItem('authToken');
    localStorage.removeItem('user');
    sessionStorage.removeItem('authToken');
  };
  
  // Get current user
  export const getCurrentUser = () => {
    const userStr = localStorage.getItem('user');
    console.log(userStr)
    if (userStr) {
      try {
        return JSON.parse(userStr);
      } catch (error) {
        console.error('Error parsing user data', error);
        return null;
      }
    }
    return null;
  }; 