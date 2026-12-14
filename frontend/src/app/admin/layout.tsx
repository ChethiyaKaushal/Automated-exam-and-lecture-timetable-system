import AdminHeader from "@/components/layout/AdminHeader";
import AdminSidebar from "@/components/layout/AdminSidebar";

export default function AdminLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <div className="min-h-screen bg-[#fcf9f2] text-slate-800 print:min-h-0 print:bg-white">
      <div className="print:hidden">
        <AdminSidebar />
        <AdminHeader />
      </div>

      <main className="min-h-screen pt-16 print:min-h-0 print:pt-0">
        {children}
      </main>
    </div>
  );
}
