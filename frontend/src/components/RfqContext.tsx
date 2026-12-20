"use client";

import React, { createContext, useContext, useEffect, useState } from "react";

export interface RfqBasketItem {
  slug: string;
  productName: string;
  model: string;
  brand: string;
  quantity: number;
  customerNotes: string;
}

interface RfqContextValue {
  items: RfqBasketItem[];
  totalQuantity: number;
  isOpen: boolean;
  openDrawer: () => void;
  closeDrawer: () => void;
  addItem: (item: Omit<RfqBasketItem, "quantity" | "customerNotes">, qty?: number) => void;
  updateQuantity: (slug: string, qty: number) => void;
  updateItemNote: (slug: string, note: string) => void;
  removeItem: (slug: string) => void;
  clearBasket: () => void;
}

const STORAGE_KEY = "seetech_rfq_basket_v1";
const RfqContext = createContext<RfqContextValue | null>(null);

export function RfqProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<RfqBasketItem[]>([]);
  const [isOpen, setIsOpen] = useState(false);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) setItems(parsed);
      }
    } catch {
      // ignore invalid storage
    }
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    } catch {
      // ignore storage quota errors
    }
  }, [items, hydrated]);

  const addItem = (item: Omit<RfqBasketItem, "quantity" | "customerNotes">, qty = 1) => {
    setItems((prev) => {
      const idx = prev.findIndex((x) => x.slug === item.slug);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = { ...next[idx], quantity: next[idx].quantity + Math.max(1, qty) };
        return next;
      }
      return [...prev, { ...item, quantity: Math.max(1, qty), customerNotes: "" }];
    });
    setIsOpen(true);
  };

  const updateQuantity = (slug: string, qty: number) => {
    setItems((prev) =>
      prev.map((x) => (x.slug === slug ? { ...x, quantity: Math.max(1, qty) } : x))
    );
  };

  const updateItemNote = (slug: string, note: string) => {
    setItems((prev) =>
      prev.map((x) => (x.slug === slug ? { ...x, customerNotes: note } : x))
    );
  };

  const removeItem = (slug: string) => {
    setItems((prev) => prev.filter((x) => x.slug !== slug));
  };

  const clearBasket = () => setItems([]);

  const totalQuantity = items.reduce((sum, i) => sum + i.quantity, 0);

  return (
    <RfqContext.Provider
      value={{
        items,
        totalQuantity,
        isOpen,
        openDrawer: () => setIsOpen(true),
        closeDrawer: () => setIsOpen(false),
        addItem,
        updateQuantity,
        updateItemNote,
        removeItem,
        clearBasket,
      }}
    >
      {children}
    </RfqContext.Provider>
  );
}

export function useRfq(): RfqContextValue {
  const ctx = useContext(RfqContext);
  if (!ctx) {
    throw new Error("useRfq must be used within RfqProvider");
  }
  return ctx;
}
