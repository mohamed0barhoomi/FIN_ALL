import salima from '../assets/salima.webp'

/** Salima, l'assistante FinAll (portrait 3D fourni par l'équipe). */
export default function SalimaAvatar({ className = '' }) {
  return <img src={salima} alt="" width="256" height="256" draggable="false" className={`block select-none object-cover ${className}`} />
}
