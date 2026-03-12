"use client"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { SidebarTrigger } from "@/components/ui/sidebar"
import { Separator } from "@/components/ui/separator"
import { UserIcon, SettingsIcon, Bell, Shield, Edit, FileText, Check } from "lucide-react" // Added Check icon
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Checkbox } from "@/components/ui/checkbox"
import { useState, useEffect } from "react"
import { addUser, getUsers, type User, type UserRole, type UserFeature } from "@/app/actions"
import { toast } from "@/components/ui/use-toast"
import { Badge } from "@/components/ui/badge"

const allFeatures: UserFeature[] = [
  "manage-roles",
  "view-analytics",
  "smartassist-intelligence-center",
  "leave-feedback",
  "content-control",
  "setup-wizard",
  "edit-targeting-script",
  "preview-pages",
  "approve-actions",
  "manage-products",
  "look-feel-customization",
  "approve-reject-updates",
  "setup-access",
]

export default function SettingsPage() {
  const [users, setUsers] = useState<User[]>([])
  const [addUserState, setAddUserState] = useState<{ success?: boolean; message?: string } | null>(null)
  const [isAddingUser, setIsAddingUser] = useState(false)

  const handleAddUser = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const formData = new FormData(form)
    const userData = {
      name: (formData.get("name") as string)?.trim() ?? newUserName,
      email: (formData.get("email") as string)?.trim() ?? newUserEmail,
      role: newUserRole,
      status: newUserStatus,
      features: newUserFeatures,
    }
    setIsAddingUser(true)
    setAddUserState(null)
    const result = await addUser(userData)
    setAddUserState(result)
    setIsAddingUser(false)
  }

  const [newUserName, setNewUserName] = useState("")
  const [newUserEmail, setNewUserEmail] = useState("")
  const [newUserRole, setNewUserRole] = useState<UserRole>("viewer")
  const [newUserStatus, setNewUserStatus] = useState<"active" | "inactive">("active") // New state for status
  const [newUserFeatures, setNewUserFeatures] = useState<UserFeature[]>([])

  useEffect(() => {
    const fetchUsers = async () => {
      const fetchedUsers = await getUsers()
      setUsers(fetchedUsers)
    }
    fetchUsers()
  }, [])

  useEffect(() => {
    if (addUserState?.success) {
      toast({
        title: "User Added!",
        description: addUserState.message,
        variant: "default",
      })
      // Clear form fields
      setNewUserName("")
      setNewUserEmail("")
      setNewUserRole("viewer")
      setNewUserStatus("active") // Reset status
      setNewUserFeatures([])
      // Re-fetch users to update the list
      const fetchUsers = async () => {
        const fetchedUsers = await getUsers()
        setUsers(fetchedUsers)
      }
      fetchUsers()
    } else if (addUserState?.message && !addUserState.success) {
      toast({
        title: "Error",
        description: addUserState.message,
        variant: "destructive",
      })
    }
  }, [addUserState])

  const handleFeatureChange = (feature: UserFeature, checked: boolean) => {
    setNewUserFeatures((prev) => (checked ? [...prev, feature] : prev.filter((f) => f !== feature)))
  }

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center space-x-2">
        <SidebarTrigger />
        <h2 className="text-3xl font-bold tracking-tight">Settings</h2>
      </div>

      <Tabs defaultValue="profile" className="space-y-6">
        <TabsList className="grid w-full grid-cols-5">
          <TabsTrigger value="profile">Profile</TabsTrigger>
          <TabsTrigger value="defaults">Defaults</TabsTrigger>
          <TabsTrigger value="integration">Integration</TabsTrigger>
          <TabsTrigger value="notification">Notification</TabsTrigger>
          <TabsTrigger value="roles">Roles & Permissions</TabsTrigger>
        </TabsList>

        <TabsContent value="profile" className="space-y-4">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight flex items-center gap-2">
              <UserIcon className="h-5 w-5" />
              Profile Settings
            </h3>
          </div>
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label htmlFor="name">Name</Label>
                <Input id="name" defaultValue="John Doe" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="email">Email</Label>
                <Input id="email" type="email" defaultValue="john@example.com" />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" placeholder="••••••••" />
            </div>
            <Button>Update Profile</Button>
          </div>
        </TabsContent>

        <TabsContent value="defaults" className="space-y-4">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight flex items-center gap-2">
              <SettingsIcon className="h-5 w-5" />
              Project Defaults
            </h3>
          </div>
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label htmlFor="defaultEnvironment">Default Environment</Label>
                <Select>
                  <SelectTrigger>
                    <SelectValue placeholder="Select environment" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="development">Development</SelectItem>
                    <SelectItem value="staging">Staging</SelectItem>
                    <SelectItem value="production">Production</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="defaultDomain">Default Domain URL</Label>
                <Input id="defaultDomain" placeholder="https://example.com" />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="dataLayerNaming">Default Data Layer Naming Conventions</Label>
              <Input id="dataLayerNaming" placeholder="dataLayer" />
            </div>
            <Button>Save Defaults</Button>
          </div>
        </TabsContent>

        <TabsContent value="integration" className="space-y-4">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight">Analytics Integration</h3>
          </div>
          <div className="space-y-6">
            <div className="space-y-4">
              <h4 className="text-sm font-medium">Google Analytics 4</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="ga4Property">Property Name</Label>
                  <Input id="ga4Property" placeholder="GA4 Property Name" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ga4Token">Bearer Token</Label>
                  <Input id="ga4Token" type="password" placeholder="••••••••" />
                </div>
              </div>
            </div>

            <Separator />

            <div className="space-y-4">
              <h4 className="text-sm font-medium">Adobe Analytics</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="adobeOrgId">Organization ID</Label>
                  <Input id="adobeOrgId" placeholder="Adobe Org ID" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="adobeReportSuite">Report Suite Name</Label>
                  <Input id="adobeReportSuite" placeholder="Report Suite" />
                </div>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="adobeCompanyId">Company ID</Label>
                  <Input id="adobeCompanyId" placeholder="Company ID" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="adobeSecretKey">Secret Key</Label>
                  <Input id="adobeSecretKey" type="password" placeholder="••••••••" />
                </div>
              </div>
            </div>

            <Button>Update Credentials</Button>
          </div>
        </TabsContent>

        <TabsContent value="notification" className="space-y-4">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight flex items-center gap-2">
              <Bell className="h-5 w-5" />
              Notification Settings
            </h3>
          </div>
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div className="space-y-0.5">
                <Label htmlFor="tagSuccess">Tag Success Alerts</Label>
                <p className="text-sm text-muted-foreground">Get notified when tags are successfully deployed</p>
              </div>
              <Switch id="tagSuccess" />
            </div>
            <div className="flex items-center justify-between">
              <div className="space-y-0.5">
                <Label htmlFor="tagFailure">Tag Failure Alerts</Label>
                <p className="text-sm text-muted-foreground">Get notified when tag deployment fails</p>
              </div>
              <Switch id="tagFailure" />
            </div>
            <div className="flex items-center justify-between">
              <div className="space-y-0.5">
                <Label htmlFor="validationComplete">Validation Complete</Label>
                <p className="text-sm text-muted-foreground">Get notified when validation processes complete</p>
              </div>
              <Switch id="validationComplete" />
            </div>
          </div>
        </TabsContent>

        <TabsContent value="roles" className="space-y-6">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight flex items-center gap-2">
              <Shield className="h-5 w-5" />
              User Roles & Permissions
            </h3>
          </div>

          {/* Add/Edit Team Member Section */}
          <div className="space-y-4">
            <h4 className="text-2xl font-bold">Add/Edit Team Member</h4>
            <p className="text-muted-foreground">
              Fill in the details to add a new team member or modify an existing one.
            </p>
            <form onSubmit={handleAddUser} className="space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="newUserName">Full Name</Label>
                  <Input
                    id="newUserName"
                    name="name"
                    placeholder="Example: John Doe"
                    required
                    value={newUserName}
                    onChange={(e) => setNewUserName(e.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="newUserEmail">Email Address</Label>
                  <Input
                    id="newUserEmail"
                    name="email"
                    type="email"
                    placeholder="Example: john.doe@example.com"
                    required
                    value={newUserEmail}
                    onChange={(e) => setNewUserEmail(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label htmlFor="newUserRole">Assign Role</Label>
                  <Select
                    name="role"
                    value={newUserRole}
                    onValueChange={(value: UserRole) => setNewUserRole(value)}
                    required
                  >
                    <SelectTrigger className="data-[state=open]:border-primary data-[state=open]:ring-primary">
                      <SelectValue placeholder="Select role" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="admin">Admin</SelectItem>
                      <SelectItem value="editor">Editor</SelectItem>
                      <SelectItem value="viewer">Viewer</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="newUserStatus">Status</Label>
                  <Select
                    name="status"
                    value={newUserStatus}
                    onValueChange={(value: "active" | "inactive") => setNewUserStatus(value)}
                    required
                  >
                    <SelectTrigger>
                      <SelectValue placeholder="Select status" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="active">Active</SelectItem>
                      <SelectItem value="inactive">Inactive</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div className="space-y-2">
                <h4 className="text-xl font-semibold">
                  Feature Permissions for {newUserRole.charAt(0).toUpperCase() + newUserRole.slice(1)}
                </h4>
                <p className="text-muted-foreground">Customize specific feature access for this user.</p>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {allFeatures.map((feature) => (
                    <Label
                      key={feature}
                      htmlFor={`feature-${feature}`}
                      className="flex items-center gap-2 cursor-pointer py-1 px-2 rounded-sm"
                    >
                      <Checkbox
                        id={`feature-${feature}`}
                        checked={newUserFeatures.includes(feature)}
                        onCheckedChange={(checked) => handleFeatureChange(feature, checked as boolean)}
                        className="data-[state=checked]:bg-primary data-[state=checked]:text-primary-foreground"
                      />
                      {feature
                        .split("-")
                        .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
                        .join(" ")}
                    </Label>
                  ))}
                </div>
                {/* Hidden input to pass selected features as a comma-separated string to FormData */}
                <input type="hidden" name="features" value={newUserFeatures.join(",")} />
              </div>

              <div className="flex justify-start space-x-2">
                <Button
                  type="submit"
                  disabled={isAddingUser}
                  className="bg-primary text-primary-foreground hover:bg-primary/90"
                >
                  <Check className="mr-2 h-4 w-4" />
                  {isAddingUser ? "Saving..." : "Save Team Member"}
                </Button>
                <Button type="button" variant="outline">
                  Cancel
                </Button>
              </div>
            </form>
          </div>

          <Separator />

          {/* Existing Users Section */}
          <div className="space-y-4">
            <h4 className="text-xl font-semibold">Existing Users</h4>
            <div className="rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Name</TableHead>
                    <TableHead>Email</TableHead>
                    <TableHead>Role</TableHead>
                    <TableHead>Status</TableHead> {/* Added Status column */}
                    <TableHead>Features</TableHead>
                    <TableHead>Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {users.map((user) => (
                    <TableRow key={user.id}>
                      <TableCell className="font-medium">{user.name}</TableCell>
                      <TableCell>{user.email}</TableCell>
                      <TableCell>
                        <Badge variant="outline">{user.role.charAt(0).toUpperCase() + user.role.slice(1)}</Badge>
                      </TableCell>
                      <TableCell>
                        <Badge variant={user.status === "active" ? "default" : "secondary"}>
                          {user.status.charAt(0).toUpperCase() + user.status.slice(1)}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-wrap gap-1">
                          {user.features.map((feature) => (
                            <Badge key={feature} variant="default" className="text-xs">
                              {feature
                                .split("-")
                                .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
                                .join(" ")}
                            </Badge>
                          ))}
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center space-x-2">
                          <Button variant="ghost" size="sm">
                            <Edit className="h-4 w-4" />
                            <span className="sr-only">Edit user</span>
                          </Button>
                          <Button variant="ghost" size="sm">
                            <FileText className="h-4 w-4" />
                            <span className="sr-only">View user log</span>
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  )
}
