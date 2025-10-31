"use client"

import { useState } from "react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Upload, X, Plus, FileText } from "lucide-react"

interface CustomUrlAuditDialogProps {
  open: boolean
  onClose: () => void
  onConfirm: (urls: string[]) => void
  environmentName: string
  defaultUrl?: string
}

export function CustomUrlAuditDialog({ 
  open, 
  onClose, 
  onConfirm, 
  environmentName,
  defaultUrl 
}: CustomUrlAuditDialogProps) {
  const [urls, setUrls] = useState<string[]>([defaultUrl || ""])
  const [bulkMode, setBulkMode] = useState(false)
  const [bulkText, setBulkText] = useState("")
  const [uploadedFile, setUploadedFile] = useState<File | null>(null)

  const handleAddUrl = () => {
    setUrls([...urls, ""])
  }

  const handleRemoveUrl = (index: number) => {
    setUrls(urls.filter((_, i) => i !== index))
  }

  const handleUrlChange = (index: number, value: string) => {
    const newUrls = [...urls]
    newUrls[index] = value
    setUrls(newUrls)
  }

  const handleBulkTextChange = (value: string) => {
    setBulkText(value)
  }

  const handleFileUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return

    setUploadedFile(file)
    
    // Read file content
    const reader = new FileReader()
    reader.onload = (e) => {
      const content = e.target?.result as string
      // Parse URLs from file (one per line or comma-separated)
      const parsedUrls = content
        .split(/[,\n]/)
        .map(url => url.trim())
        .filter(url => url.length > 0 && (url.startsWith('http://') || url.startsWith('https://')))
      
      if (parsedUrls.length > 0) {
        setUrls(parsedUrls)
      }
    }
    reader.readAsText(file)
  }

  const handleBulkConfirm = () => {
    if (urls.length === 0) {
      alert("Please upload a file with URLs")
      return
    }

    const validUrls = urls
      .map(url => url.trim())
      .filter(url => url.length > 0 && (url.startsWith('http://') || url.startsWith('https://')))
    
    if (validUrls.length === 0) {
      alert("No valid URLs found in the uploaded file")
      return
    }

    onConfirm(validUrls)
    handleClose()
  }

  const handleConfirm = () => {
    const validUrls = urls
      .map(url => url.trim())
      .filter(url => url.length > 0 && (url.startsWith('http://') || url.startsWith('https://')))
    
    if (validUrls.length === 0) {
      alert("Please enter at least one valid URL")
      return
    }

    onConfirm(validUrls)
    handleClose()
  }

  const handleClose = () => {
    setUrls([defaultUrl || ""])
    setBulkMode(false)
    setBulkText("")
    setUploadedFile(null)
    onClose()
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Re-Audit {environmentName}</DialogTitle>
          <DialogDescription>
            Enter URLs for specific page audits
          </DialogDescription>
        </DialogHeader>

        <div className="py-4 space-y-4">
          {!bulkMode ? (
            <>
              <div>
                <Label className="text-sm font-medium mb-2 block">Add URLs individually</Label>
                <div className="space-y-2">
                  {urls.map((url, index) => (
                    <div key={index} className="flex gap-2">
                      <Input
                        type="url"
                        placeholder="https://example.com/page"
                        value={url}
                        onChange={(e) => handleUrlChange(index, e.target.value)}
                        className="flex-1"
                      />
                      {urls.length > 1 && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          onClick={() => handleRemoveUrl(index)}
                          className="flex-shrink-0"
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleAddUrl}
                  className="mt-2 w-full"
                >
                  <Plus className="h-4 w-4 mr-2" />
                  Add Another URL
                </Button>
              </div>

              <Button
                type="button"
                variant="outline"
                onClick={() => setBulkMode(true)}
                className="w-full"
              >
                <Upload className="h-4 w-4 mr-2" />
                Switch to Bulk Upload
              </Button>
            </>
          ) : (
            <>
              <div>
                <Label className="text-sm font-medium mb-2 block">
                  Upload File with URLs
                </Label>
                <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-gray-400 transition-colors">
                  <input
                    type="file"
                    id="file-upload"
                    accept=".txt,.csv"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                  <label
                    htmlFor="file-upload"
                    className="cursor-pointer flex flex-col items-center gap-2"
                  >
                    <Upload className="h-8 w-8 text-gray-400" />
                    <span className="text-sm font-medium text-gray-700">
                      Click to upload or drag and drop
                    </span>
                    <span className="text-xs text-gray-500">
                      TXT or CSV file with URLs (one per line)
                    </span>
                  </label>
                  {uploadedFile && (
                    <div className="mt-4 flex items-center justify-center gap-2 text-sm text-gray-600">
                      <FileText className="h-4 w-4" />
                      <span>{uploadedFile.name}</span>
                      <span className="text-gray-400">
                        ({urls.length} URL{urls.length !== 1 ? 's' : ''} found)
                      </span>
                    </div>
                  )}
                </div>
              </div>

              <Button
                type="button"
                variant="outline"
                onClick={() => setBulkMode(false)}
                className="w-full"
              >
                Cancel Bulk Upload
              </Button>
            </>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={handleClose}>
            Cancel
          </Button>
          {!bulkMode ? (
            <Button onClick={handleConfirm} className="bg-green-600 hover:bg-green-700">
              Start Audit
            </Button>
          ) : (
            <Button 
              onClick={handleBulkConfirm} 
              className="bg-green-600 hover:bg-green-700"
              disabled={!uploadedFile || urls.length === 0}
            >
              Start Audit
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

