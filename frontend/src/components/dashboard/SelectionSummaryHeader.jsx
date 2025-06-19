import React from 'react';

const SelectionSummaryHeader = ({ 
  projectTitle, 
  onBack, 
  onReset, 
  onSaveAll,
  onExport,
  isSaving,
  isExporting,
  isAnyCardEditing 
}) => {
  return (
    <div className="flex justify-between items-center mb-4">
      {/* Left side: Back button and title */}
      <div className="flex items-center">
        <button
          onClick={onBack}
          className="mr-4 text-gray-500 hover:text-gray-700"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            className="h-5 w-5"
            viewBox="0 0 20 20"
            fill="currentColor"
          >
            <path
              fillRule="evenodd"
              d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z"
              clipRule="evenodd"
            />
          </svg>
        </button>
        <div>
          <h1 className="text-2xl font-bold">
            {projectTitle || "Project Dashboard"}
          </h1>
          <p className="text-gray-600">Selection Summary</p>
        </div>
      </div>
      
      {/* Right side: Action buttons */}
      <div className="flex space-x-2">
        <button
          onClick={onReset}
          disabled={isSaving || isAnyCardEditing}
          className={`px-4 py-2 rounded-md ${
            isSaving || isAnyCardEditing
              ? "bg-red-400 text-gray-600 cursor-not-allowed"
              : "bg-red-600 text-white hover:bg-red-700"
          }`}
        >
          {isSaving ? "Resetting..." : "Reset"}
        </button>
        
        <button
          onClick={onSaveAll}
          disabled={isSaving || isAnyCardEditing}
          className={`px-4 py-2 rounded-md ${
            isSaving || isAnyCardEditing
              ? "bg-gray-400 text-gray-600 cursor-not-allowed"
              : "bg-green-600 text-white hover:bg-green-700"
          }`}
        >
          {isSaving ? "Saving..." : "Save My Goals"}
        </button>
        
        <button
          onClick={onExport}
          disabled={isSaving || isAnyCardEditing}
          className={`px-4 py-2 rounded-md ${
            isSaving || isAnyCardEditing
              ? "bg-gray-400 text-gray-600 cursor-not-allowed"
              : "bg-[#000000] text-white hover:bg-gray-800"
          }`}
        >
          {isExporting ? "Exporting..." : "Download XDR"}
        </button>
      </div>
    </div>
  );
};

export default SelectionSummaryHeader;