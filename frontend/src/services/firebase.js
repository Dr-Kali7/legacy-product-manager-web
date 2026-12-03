/**
 * Firebase Service for Product Manager Web Application
 * Handles Firebase initialization and configuration
 */

import { initializeApp, getApps } from 'firebase/app'
import { getAuth } from 'firebase/auth'

// Firebase configuration - will be loaded from firebase-config.js
const getFirebaseConfig = () => {
  if (window.firebaseConfig) {
    return window.firebaseConfig
  }

  return {
    apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
    authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
    databaseURL: import.meta.env.VITE_FIREBASE_DATABASE_URL,
    projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
    storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
    messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
    appId: import.meta.env.VITE_FIREBASE_APP_ID,
    measurementId: import.meta.env.VITE_FIREBASE_MEASUREMENT_ID,
  }
}

let firebaseApp = null
let firebaseAuth = null

export const initFirebase = () => {
  try {
    const config = getFirebaseConfig()
    
    if (!config || !config.apiKey || 
        !config.apiKey.startsWith('AIza') || 
        config.apiKey.length < 30) {
      console.warn('Firebase configuration is missing or invalid. Google Sign-In will not be available.')
      return { app: null, auth: null }
    }
    
    if (getApps().length === 0) {
      firebaseApp = initializeApp(config)
    } else {
      firebaseApp = getApps()[0]
    }
    
    firebaseAuth = getAuth(firebaseApp)
    console.log('Firebase initialized successfully')
    
    return { app: firebaseApp, auth: firebaseAuth }
  } catch (error) {
    console.error('Error initializing Firebase:', error)
    return { app: null, auth: null }
  }
}

export const getFirebaseApp = () => {
  if (!firebaseApp) {
    const result = initFirebase()
    return result.app
  }
  return firebaseApp
}

export const getFirebaseAuth = () => {
  if (!firebaseAuth) {
    const result = initFirebase()
    return result.auth
  }
  return firebaseAuth
}

if (typeof window !== 'undefined' && !window.firebaseConfig) {
  const script = document.createElement('script')
  script.src = '/js/firebase-config.js'
  script.async = true
  document.head.appendChild(script)
}

