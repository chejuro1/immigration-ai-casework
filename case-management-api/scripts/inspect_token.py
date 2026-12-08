import os
import jwt

token = os.environ["ACCESS_TOKEN"]

claims = jwt.decode(
    token,
    options={
        "verify_signature": False,
        "verify_aud": False,
        "verify_iss": False,
    },
)

for key in ["aud", "iss", "tid", "oid", "sub", "roles", "scp", "exp"]:
    print(f"{key}: {claims.get(key)}")
