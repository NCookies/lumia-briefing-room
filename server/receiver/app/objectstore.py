"""공유 클립을 담는 오브젝트 스토리지. receiver 는 영상 바이트를 만지지 않고 사전 인증 요청(PAR) 주소만 만든다.

`OciObjectStore` 는 VM 의 인스턴스 주체로 OCI 에 인증한다(디스크에 API 키 없음). 테스트와 로컬 실행은 `MemoryObjectStore`.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Literal, Protocol

Access = Literal["read", "write"]


class ObjectStore(Protocol):
    def create_par(self, object_name: str, access: Access, expires_at: datetime) -> tuple[str, str]:
        """(PAR ID, 전체 주소)."""

    def delete_par(self, par_id: str) -> None: ...

    def object_size(self, object_name: str) -> int | None: ...

    def delete_object(self, object_name: str) -> None: ...


class MemoryObjectStore:
    def __init__(self, base_url: str = "https://objects.invalid"):
        self.base_url = base_url
        self.objects: dict[str, int] = {}
        self.pars: dict[str, dict] = {}

    def create_par(self, object_name: str, access: Access, expires_at: datetime) -> tuple[str, str]:
        par_id = secrets.token_hex(8)
        url = f"{self.base_url}/p/{par_id}/o/{object_name}"
        self.pars[par_id] = {"object": object_name, "access": access, "expires": expires_at, "url": url}
        return par_id, url

    def delete_par(self, par_id: str) -> None:
        self.pars.pop(par_id, None)

    def object_size(self, object_name: str) -> int | None:
        return self.objects.get(object_name)

    def delete_object(self, object_name: str) -> None:
        self.objects.pop(object_name, None)

    def upload(self, url: str, size: int) -> None:
        """테스트용: 쓰기 PAR 주소로 올린 것처럼 객체를 만든다."""
        par = next(p for p in self.pars.values() if p["url"] == url and p["access"] == "write")
        self.objects[par["object"]] = size


class OciObjectStore:
    def __init__(self, *, namespace: str, bucket: str, region: str):
        import oci

        self._oci = oci
        signer = oci.auth.signers.InstancePrincipalsSecurityTokenSigner()
        self._client = oci.object_storage.ObjectStorageClient(config={"region": region}, signer=signer)
        self.namespace = namespace
        self.bucket = bucket
        self.endpoint = f"https://objectstorage.{region}.oraclecloud.com"

    def create_par(self, object_name: str, access: Access, expires_at: datetime) -> tuple[str, str]:
        models = self._oci.object_storage.models
        details = models.CreatePreauthenticatedRequestDetails(
            name=f"{access}-{object_name}",
            access_type="ObjectWrite" if access == "write" else "ObjectRead",
            object_name=object_name,
            time_expires=expires_at,
        )
        par = self._client.create_preauthenticated_request(self.namespace, self.bucket, details).data
        return par.id, f"{self.endpoint}{par.access_uri}"

    def delete_par(self, par_id: str) -> None:
        try:
            self._client.delete_preauthenticated_request(self.namespace, self.bucket, par_id)
        except self._oci.exceptions.ServiceError as exc:
            if exc.status != 404:
                raise

    def object_size(self, object_name: str) -> int | None:
        try:
            response = self._client.head_object(self.namespace, self.bucket, object_name)
        except self._oci.exceptions.ServiceError as exc:
            if exc.status == 404:
                return None
            raise
        return int(response.headers["content-length"])

    def delete_object(self, object_name: str) -> None:
        try:
            self._client.delete_object(self.namespace, self.bucket, object_name)
        except self._oci.exceptions.ServiceError as exc:
            if exc.status != 404:
                raise
