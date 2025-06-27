import { NextRequest, NextResponse } from 'next/server';

export async function GET(request: NextRequest) {
  try {
    // This endpoint will be called from the frontend to debug goals data
    // Since we can't access sessionStorage/localStorage from the server,
    // we'll return instructions for debugging
    
    return NextResponse.json({
      message: "Debug endpoint for goals data",
      instructions: [
        "1. Check sessionStorage for 'project_complete_details'",
        "2. Check sessionStorage for 'xdr_goals_data'", 
        "3. Check localStorage for 'xdr_project_complete_details'",
        "4. Check for project-specific keys like 'project_{id}_goals'",
        "5. Verify the data structure contains goals array with proper relationships"
      ],
      expected_structure: {
        goals: [
          {
            goal_id: 1,
            goal_name: "Example Goal",
            kpi_categories: [
              {
                kpi_category_id: 1,
                kpi_category_name: "Example Category",
                kpis: [
                  {
                    kpi_id: 1,
                    kpi_name: "Example KPI",
                    metrics: [],
                    dimensions: []
                  }
                ]
              }
            ]
          }
        ],
        project_title: "Example Project",
        project_domain: "example.com",
        project_platform: "web"
      }
    });
    
  } catch (error) {
    console.error('Error in debug goals endpoint:', error);
    return NextResponse.json(
      { error: 'Internal server error' },
      { status: 500 }
    );
  }
} 