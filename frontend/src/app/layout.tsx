import type { Metadata } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-jakarta",
  display: "swap",
});

export const metadata: Metadata = {
  title: "SEETECH CO., LTD. — Thiết bị Broadcast & Giải pháp Truyền hình Chuyên nghiệp",
  description:
    "Công ty TNHH Công Nghệ Điện - Điện Tử Sài Gòn (SEETECH): Nhà phân phối chính thức Lumantek, Libec, Insta360, thiết bị phát sóng và sản xuất video chuyên nghiệp.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" className={plusJakarta.variable} suppressHydrationWarning>
      <body className="min-h-screen bg-white text-seetech-body antialiased" suppressHydrationWarning>
        {children}
      </body>
    </html>
  );
}
