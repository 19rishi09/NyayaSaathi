import { useEffect, useState } from "react"
import { api } from "../../lib/api"

// For a draft made from a case: loads the case's proof so it can be printed as annexures.
// Photos come back as blob: URLs (freed when the page closes); PDFs are listed by name.
export function useAnnexures(draft) {
  const caseId = Number(draft?.details?.case_id) || null
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(!!caseId)
  useEffect(() => {
    if (!caseId) {
      setItems([])
      setLoading(false)
      return
    }
    let cancelled = false
    const urls = []
    setLoading(true)
    api
      .getCase(caseId)
      .then(async (kase) => {
        const evidence = (kase.evidence ?? []).filter((e) => e.status !== "failed")
        const out = await Promise.all(
          evidence.map(async (e) => {
            let url = null
            if (e.kind === "photo") {
              try {
                url = await api.fetchEvidenceFile(caseId, e.id)
                urls.push(url)
              } catch {
                /* the photo is listed without its picture */
              }
            }
            return {
              id: e.id,
              filename: e.filename,
              kind: e.kind,
              type: e.extracted?.document_type ?? "other",
              url,
            }
          }),
        )
        if (cancelled) urls.forEach((u) => URL.revokeObjectURL(u))
        else setItems(out)
      })
      .catch(() => {})
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
      urls.forEach((u) => URL.revokeObjectURL(u))
    }
  }, [caseId])
  return { items, loading }
}
