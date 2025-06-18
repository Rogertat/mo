const API_BASE_URL = import.meta.env.VITE_API_URL;

// Events API
export const fetchEvents = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/events?skip=0`);
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    
    // Filter for active events and return in the expected format
    const activeEvents = (data.data || [])
      .filter((event) => event.is_active === true)
      .map((event) => ({
        id: event.id,
        name: event.name,
        event_name: event.name,
        is_active: event.is_active,
      }));
    return activeEvents;
  } catch (error) {
    console.error("Error fetching events:", error);
    return [];
  }
};

// eVars API
export const fetchEVars = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/evars?skip=0`);
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    
    // Filter for active eVars and return in the expected format
    const activeEVars = (data.data || [])
      .filter((evar) => evar.is_active === true)
      .map((evar) => ({
        id: evar.id,
        name: evar.name,
        evar_name: evar.name,
        is_active: evar.is_active,
      }));
    return activeEVars;
  } catch (error) {
    console.error("Error fetching eVars:", error);
    return [];
  }
};

// Props API
export const fetchProps = async () => {
  try {
    const response = await fetch(`${API_BASE_URL}/props?skip=0`);
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.message || `HTTP error! status: ${response.status}`);
    }
    
    // Filter for active props and return in the expected format
    const activeProps = (data.data || [])
      .filter((prop) => prop.is_active === true)
      .map((prop) => ({
        id: prop.id,
        name: prop.name,
        property_name: prop.name,
        is_active: prop.is_active,
      }));
    return activeProps;
  } catch (error) {
    console.error("Error fetching props:", error);
    return [];
  }
};