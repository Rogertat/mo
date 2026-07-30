Datalayer Documentation

# Embedur Project

\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_\_

# Datalayer Structure

## On Form Load

dataLayer.push({

"event": "formLoad",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Form Start

dataLayer.push({

"event": "formStart",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Form Complete

dataLayer.push({

"event": "formComplete",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Form Steps Complete

dataLayer.push({

"event": "formStepsComplete",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Abandonment

dataLayer.push({

"event": "formAbandonment",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Form Completion Time

dataLayer.push({

"event": "formCompletionTime",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Validation Errors

dataLayer.push({

"event": "formValidationError",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Internal Campaign Click

dataLayer.push({

"event": "internalcampaignClick",

"internalCampaign": {

"category": "&lt;Internal Campaign Category&gt;",

"title": "&lt;Internal Campaign Title&gt;",

"ctatext": "&lt;Internal Campaign CTA Text&gt;",

"slot": "&lt;Internal Campaign Slot&gt;"

}

});

## On Searches with Result

dataLayer.push({

"event": "searcheswithResult",

"searches": {

"withResult": "&lt;Search Keyword&gt;"

}

});

## On Searches without Result

dataLayer.push({

"event": "searcheswithoutResult",

"searches": {

"withoutResult": "&lt;Search Keyword&gt;"

}

});

## On Search Result Click

dataLayer.push({

"event": "searchresultClick",

"search": {

"resultClick": "&lt;Search Keyword&gt;"

}

});