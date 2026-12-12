import React, { Suspense } from "react";
import { MobileUploadClient } from "./MobileUploadClient";

export default function MobileUploadPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center text-[14px] text-ink-2">
          Loading mobile upload workspace...
        </div>
      }
    >
      <MobileUploadClient />
    </Suspense>
  );
}
