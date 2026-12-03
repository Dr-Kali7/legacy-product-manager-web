import firebase_admin
from firebase_admin import credentials, storage

# Path to your service account key
cred = credentials.Certificate("credentials/gcs-service-account.json")

# Initialize app with your storage bucket name
app = firebase_admin.initialize_app(cred, {"storageBucket": "brand-images-bucket.appspot.com"})

bucket = storage.bucket("brand-images-bucket", app)
pass
