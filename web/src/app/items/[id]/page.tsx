"use client";

import { useParams } from "next/navigation";
import { Suspense } from "react";

import { ItemEditor } from "@/components/item-editor";

export default function EditItemPage() {
  return (
    <Suspense>
      <EditItem />
    </Suspense>
  );
}

function EditItem() {
  const { id } = useParams<{ id: string }>();
  return <ItemEditor key={id} productId={id} />;
}
