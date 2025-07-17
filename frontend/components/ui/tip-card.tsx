"use client"

import React, { useEffect } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { X } from 'lucide-react'
import { useTips } from '@/context/tips-context'

interface TipCardProps {
  readonly id: string
  readonly title: string
  readonly children: React.ReactNode
  readonly position?: 'top-right' | 'bottom-right' | 'floating'
  readonly className?: string
  readonly showDontShowAgain?: boolean
}

export function TipCard({ 
  id, 
  title, 
  children, 
  position = 'top-right',
  className = '',
  showDontShowAgain = false
}: Readonly<TipCardProps>) {
  const { isTipVisible, dismissTip } = useTips()

  if (!isTipVisible(id)) {
    return null
  }

  const handleClose = () => {
    dismissTip(id)
  }

  useEffect(() => {
    const timer = setTimeout(() => {
      handleClose()
    }, 5000)
    return () => clearTimeout(timer)
  }, [id])


  const getPositionClasses = () => {
    switch (position) {
      case 'top-right':
        return 'absolute top-full right-0 mt-2'
      case 'bottom-right':
        return 'fixed bottom-8 right-8'
      case 'floating':
        return 'fixed bottom-8 right-8'
      default:
        return 'absolute top-full right-0 mt-2'
    }
  }

  return (
    <Card className={`${getPositionClasses()} w-96 z-50 shadow-lg ${className}`}>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-base">{title}</CardTitle>
        <Button 
          variant="ghost" 
          size="icon" 
          onClick={handleClose} 
          className="h-6 w-6"
        >
          <X className="h-4 w-4" />
          <span className="sr-only">Close tip</span>
        </Button>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground">
        {children}
      </CardContent>
    </Card>
  )
} 