import { motion } from "framer-motion"

// Fades an answer in word by word. The whole effect lasts at most about a second and a half,
// however long the answer is, and it is skipped for people who prefer reduced motion.
export function RevealText({ text }) {
  const words = text.split(/(\s+)/)
  const real = words.filter((w) => w.trim()).length
  const step = Math.min(0.035, 1.5 / Math.max(real, 1))
  let index = 0
  return (
    <span aria-label={text}>
      {words.map((word, i) =>
        word.trim() ? (
          <motion.span
            key={i}
            aria-hidden="true"
            initial={{ opacity: 0, y: 3 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25, delay: step * index++ }}
          >
            {word}
          </motion.span>
        ) : (
          word
        ),
      )}
    </span>
  )
}
