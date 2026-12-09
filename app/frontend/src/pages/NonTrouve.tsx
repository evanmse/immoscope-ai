import { Link } from 'react-router-dom';
import { Vide } from '../components/ui';

export default function NonTrouve() {
  return (
    <div className="page">
      <Vide titre="Cette page n’existe pas.">
        <Link to="/">Revenir au simulateur</Link> ou <Link to="/explorer">explorer la carte des communes</Link>.
      </Vide>
    </div>
  );
}
