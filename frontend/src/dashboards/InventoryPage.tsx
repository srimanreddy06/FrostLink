import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Boxes, Plus, ShieldAlert } from 'lucide-react'
import { api } from '@/services/api'
import { EmptyState, ErrorBanner, LoadingBlock, Panel, StatusBadge } from '@/components/UI'

export const InventoryPage: React.FC = () => {
  const qc = useQueryClient()
  const [itemName, setItemName] = useState('')
  const [category, setCategory] = useState('Blankets')
  const [quantityTotal, setQuantityTotal] = useState(100)
  const [safetyStock, setSafetyStock] = useState(40)
  const [expiryDate, setExpiryDate] = useState('')
  const [orgId, setOrgId] = useState('ORG-AREA-C')
  const [err, setErr] = useState<string | null>(null)

  const { data: items, isLoading, error, refetch } = useQuery({
    queryKey: ['inventory'],
    queryFn: api.getInventory,
  })
  const { data: orgs } = useQuery({
    queryKey: ['organisations'],
    queryFn: api.getOrganisations,
  })

  const createMut = useMutation({
    mutationFn: api.createInventory,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['inventory'] })
      setItemName('')
      setErr(null)
    },
    onError: (e: any) => setErr(e.message),
  })

  const updateMut = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: any }) => api.updateInventory(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['inventory'] }),
  })

  const handleAdd = (e: React.FormEvent) => {
    e.preventDefault()
    createMut.mutate({
      org_id: orgId,
      item_name: itemName,
      category,
      quantity_total: Number(quantityTotal),
      safety_stock: Number(safetyStock),
      expiry_date: expiryDate || undefined,
    })
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
          AidSync Inventory Management
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Real-time available vs reserved stock, safety stock guardrails, and batch quarantine controls.
        </p>
      </div>

      <Panel title="Add Inventory Batch" subtitle="Register verified warehouse stock for WarmthOS/AidSync matching.">
        <form onSubmit={handleAdd} className="grid gap-3 md:grid-cols-6">
          <input
            required
            value={itemName}
            onChange={(e) => setItemName(e.target.value)}
            placeholder="Item name (e.g. Thermal Blankets)"
            className="md:col-span-2 rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <select
            value={orgId}
            onChange={(e) => setOrgId(e.target.value)}
            className="rounded-xl border border-slate-200 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            {(orgs || []).filter((o: any) => o.org_type === 'ngo').map((o: any) => (
              <option key={o.org_id} value={o.org_id}>{o.area_code} · {o.org_id}</option>
            ))}
          </select>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-xl border border-slate-200 px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            {['Blankets', 'Jackets', 'Sweaters', 'Shoes', 'Socks', 'Winter kits', 'Packaged food', 'Other essentials'].map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <input
            type="number"
            min={1}
            value={quantityTotal}
            onChange={(e) => setQuantityTotal(Number(e.target.value))}
            placeholder="Qty"
            className="rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="number"
            min={0}
            value={safetyStock}
            onChange={(e) => setSafetyStock(Number(e.target.value))}
            placeholder="Safety Stock"
            className="rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <div className="md:col-span-6 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs">
              <span className="font-semibold text-slate-500">Optional Expiry:</span>
              <input
                type="date"
                value={expiryDate}
                onChange={(e) => setExpiryDate(e.target.value)}
                className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <button
              type="submit"
              disabled={createMut.isPending}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#0F172A] px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-[#38BDF8] dark:text-[#0F172A]"
            >
              <Plus className="h-4 w-4" />
              Add Stock Batch
            </button>
          </div>
          {err && <div className="md:col-span-6"><ErrorBanner message={err} /></div>}
        </form>
      </Panel>

      <Panel title="Warehouse Stock Ledger" subtitle="Reserved units are atomically locked for approved allocations and transfers.">
        {isLoading ? (
          <LoadingBlock />
        ) : error ? (
          <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />
        ) : !items?.length ? (
          <EmptyState title="Inventory empty" description="Add stock or induct a collected donation." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-400 dark:border-slate-800">
                <tr>
                  <th className="py-2.5 pr-3">ID / Item</th>
                  <th className="py-2.5 pr-3">Organisation</th>
                  <th className="py-2.5 pr-3">Category</th>
                  <th className="py-2.5 pr-3">Available</th>
                  <th className="py-2.5 pr-3">Reserved</th>
                  <th className="py-2.5 pr-3">Safety Stock</th>
                  <th className="py-2.5 pr-3">Expiry</th>
                  <th className="py-2.5 pr-3">Status</th>
                  <th className="py-2.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((inv: any) => (
                  <tr key={inv.inventory_id}>
                    <td className="py-3 pr-3">
                      <p className="font-semibold text-[#0F172A] dark:text-white">{inv.item_name}</p>
                      <p className="font-mono text-[10px] text-slate-400">{inv.inventory_id} · v{inv.version}</p>
                    </td>
                    <td className="py-3 pr-3 text-slate-600 dark:text-slate-300">
                      {inv.area_code} · {inv.org_name}
                    </td>
                    <td className="py-3 pr-3">{inv.category}</td>
                    <td className="py-3 pr-3 font-bold text-[#0F172A] dark:text-white">{inv.quantity_available}</td>
                    <td className="py-3 pr-3 text-amber-600 font-semibold">{inv.quantity_reserved}</td>
                    <td className="py-3 pr-3">{inv.safety_stock}</td>
                    <td className="py-3 pr-3">{inv.expiry_date || 'Non-perishable'}</td>
                    <td className="py-3 pr-3"><StatusBadge status={inv.status} /></td>
                    <td className="py-3">
                      {inv.status === 'available' ? (
                        <button
                          onClick={() => updateMut.mutate({ id: inv.inventory_id, payload: { status: 'quarantined' } })}
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-50"
                        >
                          <ShieldAlert className="h-3 w-3" />
                          Quarantine
                        </button>
                      ) : inv.status === 'quarantined' ? (
                        <button
                          onClick={() => updateMut.mutate({ id: inv.inventory_id, payload: { status: 'available' } })}
                          className="inline-flex items-center gap-1 rounded-lg border border-teal-200 px-2.5 py-1 text-[11px] font-semibold text-teal-700 hover:bg-teal-50"
                        >
                          <Boxes className="h-3 w-3" />
                          Restore
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  )
}
