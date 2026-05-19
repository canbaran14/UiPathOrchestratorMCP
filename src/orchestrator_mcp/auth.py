"""
UiPath Orchestrator Authentication Module

Handles token acquisition and management with automatic refresh.
Avoids unnecessary token requests by checking token validity.
"""

import base64
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

import httpx


class AuthenticationError(Exception):
    """Custom exception for authentication errors"""

    def __init__(self, message: str, status_code: int = None, response_body: str = None):
        self.message = message
        self.status_code = status_code
        self.response_body = response_body
        super().__init__(self.message)


@dataclass
class TokenInfo:
    """Token information with metadata"""

    access_token: str
    expires_at: datetime
    issued_at: datetime
    tenant: str = None

    @property
    def is_expired(self) -> bool:
        """Check if token is expired"""
        return datetime.utcnow() >= self.expires_at

    @property
    def is_about_to_expire(self, buffer_minutes: int = 5) -> bool:
        """Check if token will expire soon (within buffer time)"""
        buffer_time = datetime.utcnow() + timedelta(minutes=buffer_minutes)
        return buffer_time >= self.expires_at

    @property
    def remaining_seconds(self) -> int:
        """Get remaining seconds until expiration"""
        delta = self.expires_at - datetime.utcnow()
        return max(0, int(delta.total_seconds()))

    def should_refresh(self, buffer_minutes: int = 5) -> bool:
        """Check if token should be refreshed (expired or about to expire)"""
        buffer_time = datetime.utcnow() + timedelta(minutes=buffer_minutes)
        return buffer_time >= self.expires_at


class TokenManager:
    """
    Manages Orchestrator authentication tokens.

    Features:
    - Automatic token acquisition
    - Token validity checking (avoids unnecessary requests)
    - Automatic refresh when token is about to expire
    - JWT parsing for expiration detection
    """

    def __init__(
        self,
        base_url: str = None,
        username: str = None,
        password: str = None,
        tenant: str = None,
        timeout: int = 30,
        verify_ssl: bool = True,
        refresh_buffer_minutes: int = 5,
    ):
        """
        Initialize the Token Manager.

        Args:
            base_url: Orchestrator base URL (e.g., https://orchestrator.example.com)
            username: Username or email address for authentication
            password: Password for authentication
            tenant: Tenant name (default: "Default")
            timeout: Request timeout in seconds
            verify_ssl: Whether to verify SSL certificates
            refresh_buffer_minutes: Minutes before expiry to refresh token
        """
        self.base_url = (base_url or os.getenv("ORCHESTRATOR_URL", "")).rstrip("/")
        self.username = username or os.getenv("ORCHESTRATOR_USERNAME")
        self.password = password or os.getenv("ORCHESTRATOR_PASSWORD")
        self.tenant = tenant or os.getenv("ORCHESTRATOR_TENANT", "Default")
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.refresh_buffer_minutes = refresh_buffer_minutes

        # Token storage
        self._token_info: Optional[TokenInfo] = None
        self._http_client: Optional[httpx.AsyncClient] = None

        # Check for existing token in environment
        existing_token = os.getenv("ORCHESTRATOR_TOKEN")
        if existing_token:
            self._load_existing_token(existing_token)

    def _load_existing_token(self, token: str) -> None:
        """Load and validate an existing token from environment."""
        try:
            payload = self._decode_jwt_payload(token)
            if payload:
                exp = payload.get("exp")
                iat = payload.get("iat")

                if exp:
                    expires_at = datetime.utcfromtimestamp(exp)
                    issued_at = datetime.utcfromtimestamp(iat) if iat else datetime.utcnow()

                    self._token_info = TokenInfo(
                        access_token=token,
                        expires_at=expires_at,
                        issued_at=issued_at,
                        tenant=self.tenant,
                    )

                    if not self._token_info.is_expired:
                        print(f"[TokenManager] Loaded existing token, expires in {self._token_info.remaining_seconds}s")
                    else:
                        print("[TokenManager] Existing token is expired, will fetch new one")
                        self._token_info = None
        except Exception as e:
            print(f"[TokenManager] Could not parse existing token: {e}")

    def _decode_jwt_payload(self, token: str) -> Optional[dict]:
        """
        Decode JWT payload without verification.

        Args:
            token: JWT token string

        Returns:
            Decoded payload as dict, or None if parsing fails
        """
        try:
            # JWT format: header.payload.signature
            parts = token.split(".")
            if len(parts) != 3:
                return None

            # Decode payload (second part)
            payload_b64 = parts[1]

            # Add padding if needed
            padding = 4 - len(payload_b64) % 4
            if padding != 4:
                payload_b64 += "=" * padding

            payload_bytes = base64.urlsafe_b64decode(payload_b64)
            return json.loads(payload_bytes.decode("utf-8"))

        except Exception:
            return None

    async def _get_http_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client for authentication requests."""
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                timeout=self.timeout,
                verify=self.verify_ssl,
            )
        return self._http_client

    async def close(self):
        """Close HTTP client."""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

    async def authenticate(self) -> TokenInfo:
        """
        Authenticate and get a new token from Orchestrator.

        Returns:
            TokenInfo with the new token

        Raises:
            AuthenticationError: If authentication fails
        """
        if not self.username or not self.password:
            raise AuthenticationError(
                "Username and password are required for authentication. "
                "Set ORCHESTRATOR_USERNAME and ORCHESTRATOR_PASSWORD environment variables."
            )

        if not self.base_url:
            raise AuthenticationError(
                "Orchestrator URL is required. Set ORCHESTRATOR_URL environment variable."
            )

        client = await self._get_http_client()

        auth_url = f"{self.base_url}/api/account/authenticate"
        payload = {
            "tenancyName": self.tenant,
            "usernameOrEmailAddress": self.username,
            "password": self.password,
        }

        try:
            response = await client.post(
                auth_url,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()

            data = response.json()

            # Handle different response formats
            if data.get("success") and data.get("result"):
                token = data["result"]
            elif data.get("result"):
                token = data["result"]
            elif data.get("access_token"):
                token = data["access_token"]
            elif isinstance(data, str):
                token = data
            else:
                raise AuthenticationError(
                    f"Unexpected authentication response format: {data}"
                )

            # Parse token to get expiration
            payload_data = self._decode_jwt_payload(token)
            if payload_data and payload_data.get("exp"):
                expires_at = datetime.utcfromtimestamp(payload_data["exp"])
                issued_at = datetime.utcfromtimestamp(
                    payload_data.get("iat", time.time())
                )
            else:
                # Default to 1 hour if we can't parse
                expires_at = datetime.utcnow() + timedelta(hours=1)
                issued_at = datetime.utcnow()

            self._token_info = TokenInfo(
                access_token=token,
                expires_at=expires_at,
                issued_at=issued_at,
                tenant=self.tenant,
            )

            print(f"[TokenManager] New token acquired, expires in {self._token_info.remaining_seconds}s")
            return self._token_info

        except httpx.HTTPStatusError as e:
            error_body = e.response.text
            raise AuthenticationError(
                message=f"Authentication failed: {e.response.status_code}",
                status_code=e.response.status_code,
                response_body=error_body,
            )
        except httpx.RequestError as e:
            raise AuthenticationError(message=f"Authentication request failed: {str(e)}")

    async def get_token(self, force_refresh: bool = False) -> str:
        """
        Get a valid token, refreshing if necessary.

        This is the main method to use. It will:
        1. Return existing token if still valid
        2. Refresh token if about to expire
        3. Authenticate if no token exists

        Args:
            force_refresh: Force getting a new token even if current is valid

        Returns:
            Valid access token string
        """
        # Check if we need a new token
        if force_refresh or self._token_info is None or self._token_info.should_refresh(self.refresh_buffer_minutes):
            if self._token_info and not self._token_info.is_expired:
                print(f"[TokenManager] Token about to expire ({self._token_info.remaining_seconds}s remaining), refreshing...")
            elif self._token_info:
                print("[TokenManager] Token expired, getting new one...")
            else:
                print("[TokenManager] No token available, authenticating...")

            await self.authenticate()

        return self._token_info.access_token

    async def get_token_info(self) -> Optional[TokenInfo]:
        """
        Get current token info without refreshing.

        Returns:
            TokenInfo or None if no token is loaded
        """
        return self._token_info

    def has_valid_token(self) -> bool:
        """
        Check if we have a valid (non-expired) token.

        Returns:
            True if we have a valid token
        """
        return self._token_info is not None and not self._token_info.is_expired

    def get_token_status(self) -> dict:
        """
        Get detailed token status.

        Returns:
            Dict with token status information
        """
        if self._token_info is None:
            return {
                "has_token": False,
                "is_valid": False,
                "message": "No token loaded",
            }

        return {
            "has_token": True,
            "is_valid": not self._token_info.is_expired,
            "is_about_to_expire": self._token_info.should_refresh(self.refresh_buffer_minutes),
            "expires_at": self._token_info.expires_at.isoformat(),
            "issued_at": self._token_info.issued_at.isoformat(),
            "remaining_seconds": self._token_info.remaining_seconds,
            "tenant": self._token_info.tenant,
        }


# Global token manager instance
_token_manager: Optional[TokenManager] = None


def get_token_manager() -> TokenManager:
    """Get or create the global TokenManager instance."""
    global _token_manager
    if _token_manager is None:
        _token_manager = TokenManager()
    return _token_manager


async def get_valid_token(force_refresh: bool = False) -> str:
    """
    Convenience function to get a valid token.

    Args:
        force_refresh: Force getting a new token

    Returns:
        Valid access token string
    """
    manager = get_token_manager()
    return await manager.get_token(force_refresh=force_refresh)
