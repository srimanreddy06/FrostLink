import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Camera, CheckCircle2, HeartHandshake, Sparkles, Upload } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { EmptyState, ErrorBanner, LoadingBlock, Panel, StatusBadge } from '@/components/UI'

const CATEGORIES = [
  'Blankets',
  'Jackets',
  'Sweaters',
  'Shoes',
  'Socks',
  'Winter kits',
  'Packaged food',
  'Other essentials',
]

export const DonationsPage: React.FC = () => {
  const { user } = useAuth()
  const qc = useQueryClient()

  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('Blankets')
  const [aiSuggestion, setAiSuggestion] = useState<any | null>(null)
  const [quantity, setQuantity] = useState(25)
  const [condition, setCondition] = useState('New')
  const [description, setDescription] = useState('')
  const [pickupLocation, setPickupLocation] = useState('')
  const [areaCode, setAreaCode] = useState('AREA-C')
  const [availabilityDate, setAvailabilityDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [expiryDate, setExpiryDate] = useState('')
  const [imageUrl, setImageUrl] = useState('')
  const [formMsg, setFormMsg] = useState<string | null>(null)
  const [formErr, setFormErr] = useState<string | null>(null)

  const { data: donations, isLoading, error, refetch } = useQuery({
    queryKey: ['donations'],
    queryFn: api.getDonations,
  })

  const createMut = useMutation({
    mutationFn: api.createDonation,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['donations'] })
      setTitle('')
      setDescription('')
      setPickupLocation('')
      setImageUrl('')
      setAiSuggestion(null)
      setFormMsg('Donation submitted! Track its progress below.')
      setFormErr(null)
    },
    onError: (err: any) => setFormErr(err.message),
  })

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      api.updateDonationStatus(id, { status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['donations'] })
      qc.invalidateQueries({ queryKey: ['inventory'] })
    },
  })

  const handleImageFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setFormErr(null)
    try {
      const uploadRes = await api.uploadDonationImage(file)
      setImageUrl(uploadRes.image_url)

      const reader = new FileReader()
      reader.onload = async () => {
        try {
          const cls = await api.classifyDonationImage({
            filename: file.name,
            image_base64: typeof reader.result === 'string' ? reader.result : undefined,
            hint: title || description,
          })
          setAiSuggestion(cls)
          if (CATEGORIES.includes(cls.suggested_category)) {
            setCategory(cls.suggested_category)
          }
        } catch (err: any) {
          setFormErr(err.message)
        }
      }
      reader.readAsDataURL(file)
    } catch (err: any) {
      setFormErr(err.message || 'Image upload failed.')
    }
  }

  const handleClassifyHint = async () => {
    setFormErr(null)
    try {
      const cls = await api.classifyDonationImage({
        filename: `${title || 'winter_item'}.jpg`,
        hint: `${title} ${description}`,
      })
      setAiSuggestion(cls)
      if (CATEGORIES.includes(cls.suggested_category)) {
        setCategory(cls.suggested_category)
      }
    } catch (err: any) {
      setFormErr(err.message)
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setFormMsg(null)
    setFormErr(null)
    createMut.mutate({
      title,
      category,
      ai_suggested_category: aiSuggestion?.suggested_category,
      ai_confidence: aiSuggestion?.confidence,
      quantity: Number(quantity),
      condition,
      description,
      image_url: imageUrl || undefined,
      pickup_location: pickupLocation,
      area_code: areaCode,
      availability_date: availabilityDate,
      expiry_date: expiryDate || undefined,
    })
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
          Smart Donation Hub
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          AI-assisted donation intake, manual classification override, and full lifecycle tracking.
        </p>
      </div>

      {/* Create Donation Form */}
      {['donor', 'ngo', 'admin'].includes(user?.role || '') && (
        <Panel
          title="Offer Winter Relief Donation"
          subtitle="Upload a photo to let Amazon Rekognition suggest the category—you can override anytime."
        >
          <form onSubmit={handleSubmit} className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold">Donation Title</label>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., 40 Heavy Fleece Blankets"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold">
                Upload Photo (Rekognition AI Suggestion)
              </label>
              <div className="flex items-center gap-2">
                <label className="flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 px-3 py-2 text-xs font-medium text-slate-600 hover:border-[#38BDF8] dark:border-slate-700 dark:text-slate-300">
                  <Upload className="h-4 w-4 text-[#38BDF8]" />
                  <span>{imageUrl ? 'Photo uploaded' : 'Choose PNG / JPG'}</span>
                  <input type="file" accept="image/png,image/jpeg,image/webp" onChange={handleImageFile} className="hidden" />
                </label>
                <button
                  type="button"
                  onClick={handleClassifyHint}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-sky-50 px-3 py-2 text-xs font-semibold text-sky-700 hover:bg-sky-100 dark:bg-sky-950 dark:text-[#38BDF8]"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  AI Classify
                </button>
              </div>
            </div>

            {aiSuggestion && (
              <div className="md:col-span-2 rounded-xl border border-sky-200 bg-sky-50/70 p-3 text-xs dark:border-sky-900 dark:bg-sky-950/30">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-sky-900 dark:text-sky-200">
                    <Camera className="mr-1.5 inline h-3.5 w-3.5" />
                    Suggested Category: <strong>{aiSuggestion.suggested_category}</strong> ({aiSuggestion.confidence}% confidence)
                  </span>
                  <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-bold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    {aiSuggestion.adapter_mode}
                  </span>
                </div>
                <p className="mt-1 text-slate-600 dark:text-slate-400">{aiSuggestion.note}</p>
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-semibold">Category (Editable)</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-semibold">Quantity</label>
                <input
                  required
                  type="number"
                  min={1}
                  value={quantity}
                  onChange={(e) => setQuantity(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">Condition</label>
                <select
                  value={condition}
                  onChange={(e) => setCondition(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="New">New</option>
                  <option value="Gently Used">Gently Used</option>
                  <option value="Packaged">Packaged</option>
                  <option value="Refurbished">Refurbished</option>
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold">Pickup Location</label>
              <input
                required
                value={pickupLocation}
                onChange={(e) => setPickupLocation(e.target.value)}
                placeholder="Street, landmark, city"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="mb-1 block text-xs font-semibold">Region</label>
                <select
                  value={areaCode}
                  onChange={(e) => setAreaCode(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="AREA-A">Area A</option>
                  <option value="AREA-B">Area B</option>
                  <option value="AREA-C">Area C</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">Available</label>
                <input
                  required
                  type="date"
                  value={availabilityDate}
                  onChange={(e) => setAvailabilityDate(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">Expiry (if food)</label>
                <input
                  type="date"
                  value={expiryDate}
                  onChange={(e) => setExpiryDate(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
            </div>

            <div className="md:col-span-2">
              <label className="mb-1 block text-xs font-semibold">Notes / Description</label>
              <input
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Packaging details, sizes, or collection window"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>

            {formErr && (
              <div className="md:col-span-2">
                <ErrorBanner message={formErr} />
              </div>
            )}
            {formMsg && (
              <div className="md:col-span-2 flex items-center gap-2 rounded-xl border border-teal-200 bg-teal-50 px-3 py-2 text-xs text-teal-800 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-200">
                <CheckCircle2 className="h-4 w-4" />
                <span>{formMsg}</span>
              </div>
            )}

            <div className="md:col-span-2">
              <button
                type="submit"
                disabled={createMut.isPending}
                className="inline-flex items-center gap-2 rounded-xl bg-[#0F172A] px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-[#38BDF8] dark:text-[#0F172A]"
              >
                <HeartHandshake className="h-4 w-4" />
                {createMut.isPending ? 'Submitting...' : 'Submit Donation'}
              </button>
            </div>
          </form>
        </Panel>
      )}

      {/* Donations List */}
      <Panel title="Donation Lifecycle Tracker" subtitle="Submitted → Verified → Collection Scheduled → Collected → In Inventory → Delivered">
        {isLoading ? (
          <LoadingBlock />
        ) : error ? (
          <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />
        ) : !donations?.length ? (
          <EmptyState title="No donations yet" description="Submit your first winter relief donation above." />
        ) : (
          <div className="space-y-3">
            {donations.map((d: any) => (
              <div
                key={d.donation_id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200/80 p-4 dark:border-slate-800"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-400">{d.donation_id}</span>
                    <span className="font-display text-sm font-bold text-[#0F172A] dark:text-white">
                      {d.title}
                    </span>
                    <StatusBadge status={d.status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {d.quantity} {d.category} ({d.condition}) · Pickup: {d.pickup_location} ({d.area_code})
                    {d.expiry_date ? ` · Expires ${d.expiry_date}` : ''}
                  </p>
                </div>

                {(user?.role === 'ngo' || user?.role === 'admin') && (
                  <div className="flex flex-wrap gap-2">
                    {d.status === 'Submitted' && (
                      <>
                        <button
                          onClick={() => statusMut.mutate({ id: d.donation_id, status: 'Verified' })}
                          className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-700"
                        >
                          Verify
                        </button>
                        <button
                          onClick={() => statusMut.mutate({ id: d.donation_id, status: 'Rejected' })}
                          className="rounded-lg border border-rose-300 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                        >
                          Reject
                        </button>
                      </>
                    )}
                    {(d.status === 'Verified' || d.status === 'Collection Scheduled') && (
                      <button
                        onClick={() => statusMut.mutate({ id: d.donation_id, status: 'Collected' })}
                        className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-600"
                      >
                        Mark Collected
                      </button>
                    )}
                    {d.status === 'Collected' && (
                      <button
                        onClick={() => statusMut.mutate({ id: d.donation_id, status: 'In Inventory' })}
                        className="rounded-lg bg-[#14B8A6] px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-600"
                      >
                        Induct to Inventory
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}
