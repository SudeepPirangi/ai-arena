import { Link } from "react-router";
import { RouteConstants } from "../routes";

const Header = () => {
  return (
    <header>
      <nav>
        <div id="brand">
          <Link to={RouteConstants.ROOT} className="flat-link">
            AI Arena
          </Link>
        </div>
      </nav>
    </header>
  );
};

export default Header;
