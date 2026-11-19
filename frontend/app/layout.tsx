import './globals.css';
import type { Metadata } from 'next';
export const metadata:Metadata={title:'Health Twin — Personalized Health Digital Twin',description:'A personal health tracking and clinician collaboration platform'};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>}
