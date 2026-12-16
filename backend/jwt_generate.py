import secrets

if __name__ == "__main__":
    # Generate a secure random secret key for JWT
        secret_key = secrets.token_hex(32)  # Generates a 64-character hexadecimal string
        print(f"Generated JWT Secret Key: {secret_key}")