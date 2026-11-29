import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'Kisan Voice Agent — Live Dashboard',
  description: 'Glass-box dashboard for the Voice-First Vernacular Agri Agent. Monitor live calls, tool executions, farmer memory, and economic impact in real time.',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#0f172a] text-slate-100 antialiased">
        {children}
      </body>
    </html>
  )
}
