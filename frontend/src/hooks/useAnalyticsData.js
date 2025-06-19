import { useState, useEffect } from 'react';
import { fetchEvents, fetchEVars, fetchProps } from '../api/analyticsApi';

export const useAnalyticsData = () => {
  const [apiEvents, setApiEvents] = useState([]);
  const [apiEVars, setApiEVars] = useState([]);
  const [apiProps, setApiProps] = useState([]);
  
  const [isLoadingApiEvents, setIsLoadingApiEvents] = useState(false);
  const [isLoadingApiEVars, setIsLoadingApiEVars] = useState(false);
  const [isLoadingApiProps, setIsLoadingApiProps] = useState(false);

  // Load events
  useEffect(() => {
    const loadApiEvents = async () => {
      setIsLoadingApiEvents(true);
      try {
        const events = await fetchEvents();
        setApiEvents(events);
      } catch (error) {
        console.error("Error loading API events:", error);
      } finally {
        setIsLoadingApiEvents(false);
      }
    };

    loadApiEvents();
  }, []);

  // Load eVars
  useEffect(() => {
    const loadApiEVars = async () => {
      setIsLoadingApiEVars(true);
      try {
        const evars = await fetchEVars();
        setApiEVars(evars);
      } catch (error) {
        console.error("Error loading API eVars:", error);
      } finally {
        setIsLoadingApiEVars(false);
      }
    };

    loadApiEVars();
  }, []);

  // Load props
  useEffect(() => {
    const loadApiProps = async () => {
      setIsLoadingApiProps(true);
      try {
        const props = await fetchProps();
        setApiProps(props);
      } catch (error) {
        console.error("Error loading API props:", error);
      } finally {
        setIsLoadingApiProps(false);
      }
    };

    loadApiProps();
  }, []);

  return {
    apiEvents,
    apiEVars,
    apiProps,
    isLoadingApiEvents,
    isLoadingApiEVars,
    isLoadingApiProps,
  };
};