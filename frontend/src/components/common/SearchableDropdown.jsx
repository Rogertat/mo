import React, { useState, useEffect, useRef } from "react";

const SearchableDropdown = ({
  value,
  onChange,
  options = [],
  selectedItems = [],
  placeholder = "Select option",
  allowClear = true,
  className = "",
  disabled = false,
  onHighlightDuplicate,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [showConfirmation, setShowConfirmation] = useState(false);
  const [pendingSelection, setPendingSelection] = useState(null);
  const dropdownRef = useRef(null);
  const searchInputRef = useRef(null);


  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setIsOpen(false);
        setSearchTerm("");
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  
  // Focus search input when dropdown opens
  useEffect(() => {
    if (isOpen && searchInputRef.current) {
      setTimeout(() => {
        searchInputRef.current.focus();
      }, 100);
    }
  }, [isOpen]);

  // Filter options based on search term
  const filteredOptions = options.filter((option) => {
    const optionValue =
      typeof option === "string"
        ? option
        : option.name ||
          option.event_name ||
          option.evar_name ||
          option.property_name ||
          "";
    const matchesSearch = optionValue
      .toLowerCase()
      .includes(searchTerm.toLowerCase());
    return matchesSearch && optionValue.trim() !== "";
  });

  const handleSelect = (option) => {
    const optionValue =
      typeof option === "string"
        ? option
        : option.name ||
          option.event_name ||
          option.evar_name ||
          option.property_name ||
          "";

    // Check if already selected
    const alreadySelected = selectedItems.some((item) => {
      const itemValue =
        typeof item === "string"
          ? item
          : item.name ||
            item.event_name ||
            item.evar_name ||
            item.property_name ||
            "";
      return itemValue === optionValue;
    });

    if (alreadySelected) {
      setPendingSelection(optionValue);
      setShowConfirmation(true);
      setIsOpen(false);
    } else {
      onChange(optionValue);
      setIsOpen(false);
      setSearchTerm("");
    }
  };

  const handleConfirmSelection = () => {
    if (pendingSelection) {
      onChange(pendingSelection);
      
      // Call the highlight callback if provided
      if (onHighlightDuplicate) {
        onHighlightDuplicate(pendingSelection);
      }
      
      setPendingSelection(null);
      setShowConfirmation(false);
      setSearchTerm("");
    }
  };

  const handleCancelSelection = () => {
    setPendingSelection(null);
    setShowConfirmation(false);
  };

  const handleClear = (e) => {
    e.stopPropagation();
    onChange("");
    setIsOpen(false);
    setSearchTerm("");
  };

  const handleMainClick = () => {
    setIsOpen(!isOpen);
  };

  const handleSearchKeyDown = (e) => {
    if (e.key === "Escape") {
      setIsOpen(false);
      setSearchTerm("");
    } else if (e.key === "Enter" && filteredOptions.length > 0) {
      e.preventDefault();
      handleSelect(filteredOptions[0]);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
    }
  };

  const getDisplayValue = () => {
    if (value) return value;
    return placeholder;
  };

  if (disabled) {
    return (
      <div
        className={`px-2 py-1 text-sm border rounded bg-gray-100 text-gray-500 ${className}`}
      >
        {getDisplayValue()}
      </div>
    );
  }

  return (
    <div className="relative" ref={dropdownRef}>
      {/* Main dropdown trigger */}
      <div
        onClick={handleMainClick}
        className={`text-left px-2 py-1 text-xs border rounded focus:outline-none focus:ring-1 focus:ring-blue-500 max-w-[200px] h-7 flex items-center justify-between cursor-pointer ${className}`}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            handleMainClick();
          }
        }}
      >
        <span
          className={value ? "text-black truncate" : "text-gray-400 truncate"}
        >
          {getDisplayValue()}
        </span>
        <div className="flex items-center ml-1 flex-shrink-0">
          {value && allowClear && (
            <div
              onClick={handleClear}
              className="text-gray-400 hover:text-gray-600 mr-1 cursor-pointer p-1 rounded hover:bg-gray-100"
              title="Clear selection"
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  handleClear(e);
                }
              }}
            >
              <svg
                className="h-3 w-3"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </div>
          )}
          <svg
            className={`h-3 w-3 text-gray-400 transition-transform ${
              isOpen ? "rotate-180" : ""
            }`}
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M19 9l-7 7-7-7"
            />
          </svg>
        </div>
      </div>

      {isOpen && (
        <div className="absolute z-10 mt-1 w-full bg-white border border-gray-200 rounded-md shadow-lg max-h-60 overflow-hidden">
          {/* Search input */}
          <div className="p-2 border-b border-gray-200">
            <div className="relative">
              <input
                ref={searchInputRef}
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                onKeyDown={handleSearchKeyDown}
                placeholder="Search options..."
                className="w-full p-1 text-xs border border-gray-300 rounded-md focus:outline-none focus:ring-1 focus:ring-blue-500 focus:border-transparent"
              />
              <svg
                className="absolute right-2 top-1.5 h-3 w-3 text-gray-400"
                xmlns="http://www.w3.org/2000/svg"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
                />
              </svg>
            </div>
          </div>

          {/* Options list */}
          <div className="max-h-48 overflow-y-auto">
            {filteredOptions.length > 0 ? (
              <>
                {filteredOptions.map((option, index) => {
                  const optionValue =
                    typeof option === "string"
                      ? option
                      : option.name ||
                        option.event_name ||
                        option.evar_name ||
                        option.property_name ||
                        "";
                  const isSelected = selectedItems.some((item) => {
                    const itemValue =
                      typeof item === "string"
                        ? item
                        : item.name ||
                          item.event_name ||
                          item.evar_name ||
                          item.property_name ||
                          "";
                    return itemValue === optionValue;
                  });

                  return (
                    <div
                      key={`option-${index}`}
                      className={`px-3 py-1.5 text-xs hover:bg-gray-100 cursor-pointer border-b border-gray-50 last:border-b-0 ${
                        isSelected ? "bg-blue-50" : ""
                      }`}
                      onClick={() => handleSelect(option)}
                    >
                      <div className="font-medium truncate" data-id={index + 1}>
                        {optionValue}
                        {isSelected && (
                          <span className="ml-2 text-blue-600">(Selected)</span>
                        )}
                      </div>
                      {typeof option === "object" && option.description && (
                        <div className="text-xs text-gray-500 mt-0.5 truncate">
                          {option.description}
                        </div>
                      )}
                    </div>
                  );
                })}
              </>
            ) : (
              <div className="px-3 py-2 text-xs text-gray-500 text-center">
                {searchTerm
                  ? `No options found matching "${searchTerm}"`
                  : "No available options"}
              </div>
            )}
          </div>

          {/* Show count of filtered results */}
          {filteredOptions.length > 0 && (
            <div className="px-3 py-1.5 text-xs text-gray-500 bg-gray-50 border-t">
              {filteredOptions.length} options available
              {searchTerm && ` (filtered from ${options.length})`}
            </div>
          )}
        </div>
      )}

      {/* Confirmation Dialog */}
      {showConfirmation && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-4 max-w-sm w-full mx-4">
            <h3 className="text-lg font-medium mb-2">Confirm Selection</h3>
            <p className="text-sm text-gray-600 mb-4">
              The item "{pendingSelection}" is already selected. Do you still
              want to update this event?
            </p>
            <div className="flex justify-end space-x-2">
              <button
                onClick={handleCancelSelection}
                className="px-3 py-1 text-sm border border-gray-300 rounded hover:bg-gray-100"
              >
                No
              </button>
              <button
                onClick={handleConfirmSelection}
                className="px-3 py-1 text-sm bg-blue-500 text-white rounded hover:bg-blue-600"
              >
                Yes
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default SearchableDropdown;