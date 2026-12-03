/**
 * Firebase Web Configuration
 * 
 * IMPORTANT: This file needs to be configured with your Firebase Web API credentials.
 * 
 * To get these values:
 * 1. Go to Firebase Console: https://console.firebase.google.com/
 * 2. Select your project: my-firebase-project
 * 3. Go to Project Settings (gear icon) > General
 * 4. Scroll down to "Your apps" section
 * 5. If you don't have a web app, click "Add app" and select Web (</>)
 * 6. Copy the firebaseConfig object values below
 * 
 * For Google Authentication:
 * 1. Go to Authentication > Sign-in method
 * 2. Enable Google as a sign-in provider
 * 3. Add authorized domains (your domain)
 */

const firebaseConfig = {
    apiKey: "YOUR_FIREBASE_API_KEY",
    authDomain: "my-firebase-project.firebaseapp.com",
    databaseURL: "https://my-firebase-project-default-rtdb.your-region.firebasedatabase.app",
    projectId: "my-firebase-project",
    storageBucket: "my-firebase-project.firebasestorage.app",
    messagingSenderId: "YOUR_MESSAGING_SENDER_ID",
    appId: "YOUR_FIREBASE_APP_ID",
    measurementId: "YOUR_MEASUREMENT_ID"
};

// Export configuration
window.firebaseConfig = firebaseConfig;

