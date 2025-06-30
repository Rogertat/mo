"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function DebugPage() {
  const [sessionData, setSessionData] = useState<Record<string, any>>({});
  const [localData, setLocalData] = useState<Record<string, any>>({});
  const [activeTab, setActiveTab] = useState("session");

  useEffect(() => {
    loadStorageData();
  }, []);

  const loadStorageData = () => {
    // Get session storage data
    const sessionItems: Record<string, any> = {};
    for (let i = 0; i < sessionStorage.length; i++) {
      const key = sessionStorage.key(i);
      if (key) {
        try {
          const value = sessionStorage.getItem(key);
          sessionItems[key] = value ? JSON.parse(value) : value;
        } catch (e) {
          sessionItems[key] = sessionStorage.getItem(key);
        }
      }
    }
    setSessionData(sessionItems);

    // Get local storage data
    const localItems: Record<string, any> = {};
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key) {
        try {
          const value = localStorage.getItem(key);
          localItems[key] = value ? JSON.parse(value) : value;
        } catch (e) {
          localItems[key] = localStorage.getItem(key);
        }
      }
    }
    setLocalData(localItems);
  };

  const clearStorage = (type: "session" | "local") => {
    if (type === "session") {
      sessionStorage.clear();
      setSessionData({});
    } else {
      localStorage.clear();
      setLocalData({});
    }
  };

  const removeItem = (type: "session" | "local", key: string) => {
    if (type === "session") {
      sessionStorage.removeItem(key);
      const newData = { ...sessionData };
      delete newData[key];
      setSessionData(newData);
    } else {
      localStorage.removeItem(key);
      const newData = { ...localData };
      delete newData[key];
      setLocalData(newData);
    }
  };

  const formatValue = (value: any): string => {
    if (typeof value === "object" && value !== null) {
      return JSON.stringify(value, null, 2);
    }
    return String(value);
  };

  return (
    <div className="container mx-auto py-8">
      <h1 className="text-3xl font-bold mb-6">Storage Debug Page</h1>
      <div className="mb-4">
        <Button onClick={loadStorageData} className="mr-2">
          Refresh Data
        </Button>
      </div>

      <Tabs defaultValue="session" value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="session">Session Storage ({Object.keys(sessionData).length})</TabsTrigger>
          <TabsTrigger value="local">Local Storage ({Object.keys(localData).length})</TabsTrigger>
        </TabsList>

        <TabsContent value="session">
          <div className="mb-4">
            <Button variant="destructive" onClick={() => clearStorage("session")}>
              Clear All Session Storage
            </Button>
          </div>

          {Object.keys(sessionData).length === 0 ? (
            <p>No session storage data found.</p>
          ) : (
            <div className="space-y-4">
              {Object.entries(sessionData).map(([key, value]) => (
                <Card key={key}>
                  <CardHeader className="pb-2">
                    <div className="flex justify-between items-start">
                      <CardTitle className="text-lg font-semibold break-all">{key}</CardTitle>
                      <Button 
                        variant="outline" 
                        size="sm" 
                        onClick={() => removeItem("session", key)}
                        className="ml-2"
                      >
                        Remove
                      </Button>
                    </div>
                    <CardDescription>
                      {typeof value === "object" && value !== null 
                        ? `Object with ${Object.keys(value).length} properties` 
                        : typeof value}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <pre className="bg-gray-100 dark:bg-gray-800 p-3 rounded-md overflow-auto max-h-96 text-sm">
                      {formatValue(value)}
                    </pre>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="local">
          <div className="mb-4">
            <Button variant="destructive" onClick={() => clearStorage("local")}>
              Clear All Local Storage
            </Button>
          </div>

          {Object.keys(localData).length === 0 ? (
            <p>No local storage data found.</p>
          ) : (
            <div className="space-y-4">
              {Object.entries(localData).map(([key, value]) => (
                <Card key={key}>
                  <CardHeader className="pb-2">
                    <div className="flex justify-between items-start">
                      <CardTitle className="text-lg font-semibold break-all">{key}</CardTitle>
                      <Button 
                        variant="outline" 
                        size="sm" 
                        onClick={() => removeItem("local", key)}
                        className="ml-2"
                      >
                        Remove
                      </Button>
                    </div>
                    <CardDescription>
                      {typeof value === "object" && value !== null 
                        ? `Object with ${Object.keys(value).length} properties` 
                        : typeof value}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <pre className="bg-gray-100 dark:bg-gray-800 p-3 rounded-md overflow-auto max-h-96 text-sm">
                      {formatValue(value)}
                    </pre>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
} 